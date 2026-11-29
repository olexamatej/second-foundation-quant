"""H3 history walk-forward (engine = research/why_live/march_flip/hist.py, base a_live = v2r + live shift).
  nice -n 19 .venv/bin/python research/aggr/h3/hist.py --start .. --end .. --out ..
"""
from __future__ import annotations

import argparse, json, sys, time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(ROOT / "research/why_live/march_flip"))

from bot import backtest as bk  # noqa: E402
from bot import strategy_v2r as v2r  # noqa: E402
from bot._v1_backtest import load_curves  # noqa: E402
from bot._v2_backtest import clear_book  # noqa: E402
from bot.impact import REALISED_K_IMBALANCE  # noqa: E402
from variants import VARIANTS, shift  # noqa: E402
from h3var import plan, book  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--start"); ap.add_argument("--end"); ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    archive = bk.newest_archive(bk.DEFAULT_HISTORY)
    tz = json.loads((archive / "manifest.json").read_text()).get("market_tz", "UTC")
    prices, curves = bk.load_prices(archive), load_curves(archive)
    start, end = pd.Timestamp(a.start, tz="UTC"), pd.Timestamp(a.end, tz="UTC")
    rows, t0, store = [], time.time(), {}
    for day_str, day in prices.groupby("delivery_day", sort=True):
        if not start <= day["delivery_utc"].iloc[0] < end or day["realised"].isna().all():
            continue
        known = bk.known_spreads(prices, day["gate_utc"].iloc[0])
        brief = bk.make_brief(day, tz, 20.0, -500.0, 4000.0, 1)
        try:
            pr = v2r.predict(brief, known)
        except Exception:
            pr = None
        if pr is None:
            continue
        D = pd.Timestamp(day_str, tz="UTC")
        st = pd.Series(store, dtype=float)
        if len(st):
            st.index = pd.DatetimeIndex(st.index)
        sh = shift(known, st, D, *VARIANTS["a_live"][1:]) if len(st) else 0.0
        tt = pd.to_datetime(pr["delivery_utc"], utc=True)
        store.update(zip(tt, pr["s_hat"]))
        s2 = pr["s_v2"].to_numpy(float); ov = pr["s_hat"].to_numpy(float) - s2
        P, hd, dd = plan(s2, ov, sh)
        by_t = day.set_index("delivery_utc")
        for i, (t, dh) in enumerate(zip(tt, pr["d_hat"])):
            r = by_t.loc[t]
            cv = curves.get(t)
            if cv is None or not np.isfinite(r["realised"]):
                continue
            for v, (sv, fv) in P.items():
                for kind in ("rb", "rs"):
                    for L in (60.0, 180.0):
                        lad = book(kind, sv[i], dh, L, 10, fv[i])
                        if lad:
                            base, p, fills = clear_book(*cv, lad)
                            net = float(sum(f * (1 if o[0] == "buy" else -1) for f, o in zip(fills, lad)))
                            da = r["da"] + (p - base)
                            pnl = net * (r["realised"] - REALISED_K_IMBALANCE * net - da)
                        else:
                            net = pnl = 0.0
                        rows.append({"variant": v, "book": kind, "day": day_str, "hour": t.hour, "mw": L,
                                     "net": net, "pnl": pnl, "spread": r["spread"], "hd": bool(hd[i]), "dd": bool(dd),
                                     "s2": s2[i], "ov": ov[i]})
    out = pd.DataFrame(rows)
    out.to_parquet(a.out)
    print(f"{out['day'].nunique()} days, {time.time() - t0:.0f}s -> {a.out}")


if __name__ == "__main__":
    main()
