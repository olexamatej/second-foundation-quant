"""Summarise research/lag1/out/v2rd_*.parquet: totals, paired daily t vs v2 and vs v2r, per quarter, fills.

  .venv/bin/python research/lag1/analyze_v2rd.py
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

OUT = Path(__file__).resolve().parent / "out"


def t(x):
    return x.mean() / x.std(ddof=1) * np.sqrt(len(x)) if x.std() > 0 else 0.0


def main() -> None:
    d = pd.concat([pd.read_parquet(f) for f in sorted(OUT.glob("v2rd_*.parquet"))], ignore_index=True)
    days = sorted(d["day"].unique())
    daily = d.groupby(["mw", "strategy", "day"])["pnl"].sum().unstack("day").reindex(columns=days, fill_value=0.0)
    pd.set_option("display.width", 250)
    print(f"{len(days)} days {days[0]}..{days[-1]}")
    rows = []
    for mw in sorted(d["mw"].unique()):
        for s in ["v2", "v2r", "v2rd", "v2r_dadj"]:
            x = daily.loc[(mw, s)]
            dd = d[(d["mw"] == mw) & (d["strategy"] == s)]
            sells = dd[dd["side"] == "sell"]
            rows.append({"mw": mw, "strategy": s, "pnl": round(x.sum()), "t_vs_v2": round(t(x - daily.loc[(mw, "v2")]), 2),
                         "t_vs_v2r": round(t(x - daily.loc[(mw, "v2r")]), 2), "worst_day": round(x.min()),
                         "worst5": round(x.nsmallest(5).sum()), "sell_fill": round((sells["filled"] > 0).mean(), 3),
                         "buy_fill": round((dd[dd["side"] == "buy"]["filled"] > 0).mean(), 3)})
    print(pd.DataFrame(rows).to_string(index=False))
    q = pd.PeriodIndex(pd.to_datetime(days), freq="Q").astype(str)
    for a, b in (("v2rd", "v2"), ("v2rd", "v2r"), ("v2r", "v2")):
        out = {}
        for mw in sorted(d["mw"].unique()):
            out[f"{mw:g}MW"] = (daily.loc[(mw, a)] - daily.loc[(mw, b)]).groupby(q).agg(
                lambda s: f"{s.sum():+.0f} (t{t(s):+.1f})")
        print(f"\nper quarter, paired daily {a} − {b} (sum EUR, t):")
        print(pd.DataFrame(out).to_string())
    first = d.drop_duplicates("day").set_index("day")
    print("\nbias (DA − D̂) per quarter:", first.groupby(q[np.searchsorted(days, first.index)])["bias"].describe()[["mean", "std", "min", "max"]].round(1).to_string())
    print("v2rd bias inactive (n<12) days:", int((first["bias_n"] < 12).sum()), "| |bias|>100:", int((first["bias"].abs() > 100).sum()))
    print("v2rd vs research bias max abs diff (when both active):",
          round(float((first["bias"] - first["rbias"])[first["bias_n"] >= 12].abs().max()), 4))


if __name__ == "__main__":
    main()
