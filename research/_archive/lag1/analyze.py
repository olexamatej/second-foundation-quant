"""Summarise research/lag1/out/bt_*.parquet: v2 vs v2r variants by limit and window, paired daily t-stats.

  .venv/bin/python research/lag1/analyze.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from bot import _v1_core as v1  # noqa: E402

OUT = ROOT / "research" / "lag1" / "out"


def main() -> None:
    d = pd.concat([pd.read_parquet(f) for f in sorted(OUT.glob("bt_*.parquet"))], ignore_index=True)
    days = sorted(d["day"].unique())
    # daily mean spread sign flip: sign(mean D) != sign(mean D−1) (full days, history)
    h = v1.history_spreads()
    dm = h.groupby(h["delivery_utc"].dt.strftime("%Y-%m-%d"))["spread"].mean()
    flip = (np.sign(dm) != np.sign(dm.shift(1)))
    hits = d[d["net"].abs() > 1e-9].assign(hit=lambda x: np.sign(x["net"]) == np.sign(x["spread"]))
    daily = d.groupby(["mw", "strategy", "day"])["pnl"].sum().unstack("day").reindex(columns=days, fill_value=0.0)
    pd.set_option("display.width", 250)
    rows = []
    for mw in sorted(d["mw"].unique()):
        base = daily.loc[(mw, "v2")]
        for strat in ["v2", "v2r", "v2r_dadj", "v2r_mkt"]:
            if (mw, strat) not in daily.index:
                continue
            x = daily.loc[(mw, strat)]
            r = {"mw": mw, "strategy": strat}
            for n in (30, 90, None):
                xs, bs = (x, base) if n is None else (x.iloc[-n:], base.iloc[-n:])
                k = "all" if n is None else f"{n}d"
                diff = xs - bs
                r[f"pnl_{k}"] = round(xs.sum())
                r[f"t_{k}"] = round(diff.mean() / diff.std(ddof=1) * np.sqrt(len(diff)), 2) if diff.std() > 0 else 0.0
            hh = hits[(hits["mw"] == mw) & (hits["strategy"] == strat)]
            r["hit"] = round(hh["hit"].mean(), 3)
            r["worst_day"] = round(x.min())
            r["worst5_sum"] = round(x.nsmallest(5).sum())
            fl = flip.reindex(x.index).fillna(False).to_numpy()
            r["pnl_flipdays"] = round(x[fl].sum())
            r["pnl_noflip"] = round(x[~fl].sum())
            rows.append(r)
    print(f"{len(days)} days {days[0]}..{days[-1]}; flip days {int(flip.reindex(days).fillna(False).sum())}; "
          f"t_* = paired daily t of (variant − v2)")
    print(pd.DataFrame(rows).to_string(index=False))
    print("\nper quarter, paired daily diff v2r − v2 (sum EUR, t):")
    q = pd.PeriodIndex(pd.to_datetime(days), freq="Q").astype(str)
    out = {}
    for mw in sorted(d["mw"].unique()):
        diff = (daily.loc[(mw, "v2r")] - daily.loc[(mw, "v2")]).groupby(q).agg(
            lambda s: f"{s.sum():+.0f} (t{s.mean() / s.std(ddof=1) * np.sqrt(len(s)):+.1f})" if s.std() > 0 else "0")
        out[f"{mw:g}MW"] = diff
    print(pd.DataFrame(out).to_string())
    fb = d.drop_duplicates("day")["fallback"].sum()
    print(f"\nv2r fell back to v2 on {int(fb)} of {len(days)} days")


if __name__ == "__main__":
    main()
