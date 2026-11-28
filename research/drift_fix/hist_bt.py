"""Walk-forward history gate of v2rb (drift shift on Ŝ_v2r) vs v2r, bot/_v2_backtest.py engine (DA-curve clearing +
realised self-impact), same day loop / briefs / known_spreads(gate) as research/lag1/bt.py.

Ŝ_v2r per day from strategy_v2r.predict (per-gate fit); the shift uses the Ŝ_v2r of earlier days of this run
(the first MIN_DAYS+2 days of a chunk have no shift).

  nice -n 19 .venv/bin/python research/drift_fix/hist_bt.py --start 2023-07-01 --end 2024-01-01 --out research/drift_fix/out/h_a.parquet
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from bot import backtest as bk  # noqa: E402
from bot import _v2rb_core as cb  # noqa: E402
from bot import strategy_v2 as v2  # noqa: E402
from bot import strategy_v2r as v2r  # noqa: E402
from bot._v1_backtest import load_curves  # noqa: E402
from bot._v2_backtest import clear_book  # noqa: E402
from bot.impact import REALISED_K_IMBALANCE  # noqa: E402

VARIANTS = {"v2r": (0.0, 10.0)} | {f"k{k}_hl{hl:g}": (k, hl) for k in (0.25, 0.5) for hl in (7.0, 10.0, 14.0)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limits", default="20,60,180")
    ap.add_argument("--start", default="2023-07-01")
    ap.add_argument("--end", default="2025-01-01")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    archive = bk.newest_archive(bk.DEFAULT_HISTORY)
    tz = json.loads((archive / "manifest.json").read_text()).get("market_tz", "UTC")
    prices, curves = bk.load_prices(archive), load_curves(archive)
    limits = [float(x) for x in a.limits.split(",")]
    start, end = pd.Timestamp(a.start, tz="UTC"), pd.Timestamp(a.end, tz="UTC")
    rows, t0, store = [], time.time(), {}
    for day_str, day in prices.groupby("delivery_day", sort=True):
        if not start <= day["delivery_utc"].iloc[0] < end or day["realised"].isna().all():
            continue
        gate = day["gate_utc"].iloc[0]
        known = bk.known_spreads(prices, gate)
        brief = bk.make_brief(day, tz, limits[0], -500.0, 4000.0, 1)
        try:
            pr = v2r.predict(brief, known)
        except Exception:
            pr = None
        if pr is None:
            continue
        D = pd.Timestamp(day_str, tz="UTC")
        shat = pd.Series(store, dtype=float)
        if len(shat):
            shat.index = pd.DatetimeIndex(shat.index)
        shifts = {}
        for name, (k, hl) in VARIANTS.items():
            s = cb.shift(known, shat, D, k, hl, 5, 15.0) if len(shat) else None
            shifts[name] = 0.0 if s is None else s
        store.update(zip(pd.to_datetime(pr["delivery_utc"], utc=True), pr["s_hat"]))
        by_t = day.set_index("delivery_utc")
        for t, s0, dh in zip(pd.to_datetime(pr["delivery_utc"], utc=True), pr["s_hat"], pr["d_hat"]):
            r = by_t.loc[t]
            cv = curves.get(t)
            if cv is None or not np.isfinite(r["realised"]):
                continue
            for name, sh in shifts.items():
                for L in limits:
                    lad = v2.ladder(s0 + sh, dh, L, 1, -500.0, 4000.0)
                    if not lad:
                        continue
                    base, p, fills = clear_book(*cv, lad)
                    net = float(sum(f * (1 if o[0] == "buy" else -1) for f, o in zip(fills, lad)))
                    da = r["da"] + (p - base)
                    realised = r["realised"] - REALISED_K_IMBALANCE * net
                    rows.append({"variant": name, "day": day_str, "hour": t.hour, "mw": L, "shift": sh,
                                 "net": net, "pnl": net * (realised - da), "spread": r["spread"], "s_hat": s0 + sh})
    out = pd.DataFrame(rows)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    out.to_parquet(a.out)
    print(f"{out['day'].nunique()} days, {time.time() - t0:.0f}s -> {a.out}")


if __name__ == "__main__":
    main()
