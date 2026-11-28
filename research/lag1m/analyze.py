"""Paired daily diff of every variant vs v2rb: live replay (w1 model, w2 reconstructed) and history.

  .venv/bin/python research/lag1m/analyze.py live|hist
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

OUT = Path(__file__).parent / "out"


def t(x: pd.Series) -> float:
    return float(x.mean() / x.std(ddof=1) * np.sqrt(len(x))) if len(x) > 1 and x.std() > 0 else 0.0


def table(R: pd.DataFrame, title: str) -> None:
    daily = R.groupby(["mw", "variant", "day"])["pnl"].sum().unstack("day").fillna(0.0)
    rows = []
    for mw in sorted(R["mw"].unique()):
        base = daily.loc[(mw, "v2rb")]
        for v in daily.loc[mw].index:
            x = daily.loc[(mw, v)]
            d = x - base
            rows.append({"mw": mw, "variant": v, "days": len(x), "pnl": round(x.sum()), "diff": round(d.sum()),
                         "t": round(t(d), 2), "win%": round((d > 0).mean() * 100), "worst_day": round(x.min()),
                         "worst_diff": round(d.min())})
    pd.set_option("display.width", 250)
    print(f"\n== {title} (diff vs v2rb) ==\n" + pd.DataFrame(rows).to_string(index=False))


def main() -> None:
    if (sys.argv[1:] or ["live"])[0] == "live":
        R = pd.read_parquet(OUT / "live_replay.parquet")
        for w, g in R.groupby("win"):
            table(g, f"live {w} {g.day.min()}..{g.day.max()}")
        table(R, "live all")
        x = R[(R.mw == 20)].groupby(["variant", "day"])["pnl"].sum().unstack("variant")
        print("\n20 MW by day (selected):\n", x[["v2rb", "w0.5", "w1.0", "thr20", "v2rb_agg20", "w0.5_agg20"]]
              .join(R[R.mw == 20].groupby("day")["am"].first()).round(0).tail(30).to_string())
    else:
        R = pd.concat([pd.read_parquet(f) for f in sorted(OUT.glob("h_*.parquet"))], ignore_index=True)
        table(R, f"history {R.day.min()}..{R.day.max()}")
        q = pd.PeriodIndex(pd.to_datetime(R["day"]), freq="Q").astype(str)
        for v in sys.argv[2:]:
            for mw in (60.0, 180.0):
                g = R[(R.mw == mw)]
                dd = g.groupby(["variant", "day"])["pnl"].sum().unstack("variant")
                d = dd[v] - dd["v2rb"]
                qq = pd.PeriodIndex(pd.to_datetime(d.index), freq="Q").astype(str)
                print(f"{v} {mw:g}MW per quarter:", d.groupby(qq).agg(lambda s: f"{s.sum():+.0f}(t{t(s):+.1f})").to_dict())


if __name__ == "__main__":
    main()
