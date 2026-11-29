"""Record v2rb's (default) or v2rd's per-hour inputs to sizing (Ŝ, D̂, bias shift) on the walk-forward, as bot/strategy_v2rd.decide sees them.

Known spreads carry `da` (as bot/run.py), v2rd's D̂ cache is built from the days it decided (as live). The cache needs
7 days, so each chunk starts WARM days before --start and drops them. Output: one row per product with
delivery_utc, day, s_hat, d_hat, shift (0 when v2rd falls back to v2r), mode (v2rd|v2r|v2).

  nice -n 19 .venv/bin/python research/sizing/record.py --start 2023-07-01 --end 2023-12-01 --out runs/research/sizing/rec_a.parquet
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from bot import backtest as bk  # noqa: E402

WARM = 60  # v2rd bias needs 7 d, v2rb drift EWMA (hl 10 d) needs more


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default="2023-07-01")
    ap.add_argument("--end", default="2100-01-01")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--base", choices=["v2rd", "v2rb"], default="v2rb")
    a = ap.parse_args()
    os.environ["SF_V2RD_DHAT"] = tempfile.mkstemp(suffix="_v2rd_dhat.jsonl")[1]  # never runs/live
    from bot import strategy_v2, strategy_v2r, strategy_v2rd as rd
    from bot import strategy_v2rb as rb

    archive = bk.newest_archive(bk.DEFAULT_HISTORY)
    tz = json.loads((archive / "manifest.json").read_text()).get("market_tz", "UTC")
    prices = bk.load_prices(archive)
    start, end = pd.Timestamp(a.start, tz="UTC"), pd.Timestamp(a.end, tz="UTC")
    warm_start = start - pd.Timedelta(days=WARM)
    rows, t0 = [], time.time()
    for day_str, day in prices.groupby("delivery_day", sort=True):
        t_first = day["delivery_utc"].iloc[0]
        if not warm_start <= t_first < end or day["realised"].isna().all():
            continue
        gate = day["gate_utc"].iloc[0]
        k = prices[(prices["end_utc"] <= gate) & prices["spread"].notna()]
        known = k[["delivery_utc", "spread", "da"]].reset_index(drop=True)
        brief = bk.make_brief(day, tz, 60.0, -500.0, 4000.0, 10)
        # mirror strategy_v2rd.decide
        pred = strategy_v2r.predict(brief, known)
        mode, shift = "v2r", 0.0
        if pred is None:
            pred = strategy_v2.predict(brief, known)
            mode = "v2"
            if pred is not None:
                rd.remember(pred, gate)
        else:
            drift = rb.drift_shift(brief, known, pred) if a.base == "v2rb" else None  # records Ŝ_v2r as live
            b, n = rd.bias(known, gate, rd._DHAT)
            rd.remember(pred, gate)
            if n >= rd.MIN_HOURS and np.isfinite(b) and abs(b) <= rd.MAX_ABS_BIAS:
                mode, shift = "v2rd", b
            if drift is not None and drift != 0.0:  # v2rb: Ŝ' = Ŝ_v2r + drift, limits off D̂ + bias (or D̂)
                pred = pred.assign(s_hat=pred["s_hat"] + drift)
                mode = "v2rb"
        if pred is None or t_first < start:
            continue
        rows.append(pd.DataFrame({"delivery_utc": pd.to_datetime(pred["delivery_utc"], utc=True), "day": day_str,
                                  "s_hat": pred["s_hat"].astype(float).to_numpy(),
                                  "d_hat": pred["d_hat"].astype(float).to_numpy(), "shift": shift, "mode": mode,
                                  "drift": float(drift) if pred is not None and mode == "v2rb" else 0.0}))
    out = pd.concat(rows, ignore_index=True)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    out.to_parquet(a.out)
    print(f"{out['day'].nunique()} days, modes {out.groupby('mode').size().to_dict()}, {time.time() - t0:.0f}s -> {a.out}")


if __name__ == "__main__":
    main()
