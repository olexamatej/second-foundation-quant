"""History walk-forward of the March-flip Ŝ variants (variants.py), engine and day loop of research/drift_fix/hist_bt.py
(DA-curve clearing + realised self-impact, known_spreads(gate)). Read-only. Book: v2.ladder off D̂, n = 1 at 20 MW,
10 at 60/180 (as live.py). Residual stores per base (Ŝ_v2r, Ŝ_v2 = predict's s_v2) from earlier days of the chunk.

  nice -n 19 .venv/bin/python research/why_live/march_flip/hist.py --start 2023-07-01 --end 2024-01-01 --out research/why_live/march_flip/out/h_a.parquet
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).parent))

from bot import backtest as bk  # noqa: E402
from bot import strategy_v2 as v2  # noqa: E402
from bot import strategy_v2r as v2r  # noqa: E402
from bot._v1_backtest import load_curves  # noqa: E402
from bot._v2_backtest import clear_book  # noqa: E402
from bot.impact import REALISED_K_IMBALANCE  # noqa: E402
from variants import VARIANTS, shift  # noqa: E402

USE = ["a_live", "e_noshift", "b_v2_shift", "d_am", "d_am_hl5_k1", "c_hl5_k1_cap15", "c_hl5_k0.5_cap15", "c_hl3_k1_cap15"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default="2023-07-01")
    ap.add_argument("--end", default="2025-01-01")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    archive = bk.newest_archive(bk.DEFAULT_HISTORY)
    tz = json.loads((archive / "manifest.json").read_text()).get("market_tz", "UTC")
    prices, curves = bk.load_prices(archive), load_curves(archive)
    start, end = pd.Timestamp(a.start, tz="UTC"), pd.Timestamp(a.end, tz="UTC")
    rows, t0, store = [], time.time(), {"v2r": {}, "v2": {}}
    for day_str, day in prices.groupby("delivery_day", sort=True):
        if not start <= day["delivery_utc"].iloc[0] < end or day["realised"].isna().all():
            continue
        gate = day["gate_utc"].iloc[0]
        known = bk.known_spreads(prices, gate)
        brief = bk.make_brief(day, tz, 20.0, -500.0, 4000.0, 1)
        try:
            pr = v2r.predict(brief, known)
        except Exception:
            pr = None
        if pr is None:
            continue
        D = pd.Timestamp(day_str, tz="UTC")
        st = {}
        for b, d in store.items():
            s = pd.Series(d, dtype=float)
            if len(s):
                s.index = pd.DatetimeIndex(s.index)
            st[b] = s
        sh = {v: (shift(known, st[VARIANTS[v][0]], D, *VARIANTS[v][1:]) if len(st[VARIANTS[v][0]]) else 0.0) for v in USE}
        tt = pd.to_datetime(pr["delivery_utc"], utc=True)
        store["v2r"].update(zip(tt, pr["s_hat"]))
        store["v2"].update(zip(tt, pr["s_v2"]))
        by_t = day.set_index("delivery_utc")
        for t, s_r, s_2, dh in zip(tt, pr["s_hat"], pr["s_v2"], pr["d_hat"]):
            r = by_t.loc[t]
            cv = curves.get(t)
            if cv is None or not np.isfinite(r["realised"]):
                continue
            for v in USE:
                s = (s_r if VARIANTS[v][0] == "v2r" else s_2) + sh[v]
                for L in (20.0, 60.0, 180.0):
                    lad = v2.ladder(s, dh, L, 1 if L == 20.0 else 10, -500.0, 4000.0)
                    if not lad:
                        continue
                    base, p, fills = clear_book(*cv, lad)
                    net = float(sum(f * (1 if o[0] == "buy" else -1) for f, o in zip(fills, lad)))
                    da = r["da"] + (p - base)
                    realised = r["realised"] - REALISED_K_IMBALANCE * net
                    rows.append({"variant": v, "day": day_str, "hour": t.hour, "mw": L, "shift": sh[v],
                                 "net": net, "pnl": net * (realised - da), "spread": r["spread"], "s_hat": s})
    out = pd.DataFrame(rows)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    out.to_parquet(a.out)
    print(f"{out['day'].nunique()} days, {time.time() - t0:.0f}s -> {a.out}")


if __name__ == "__main__":
    main()
