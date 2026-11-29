"""Summaries: live per-hour residuals, live replay and history paired vs v2rb.

  .venv/bin/python research/why_live/hourly/analyze.py [live|hist|resid]
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

OUT = Path(__file__).parent / "out"
pd.set_option("display.width", 250)


def tstat(x) -> float:
    x = pd.Series(x).dropna()
    return float(x.mean() / x.std(ddof=1) * np.sqrt(len(x))) if len(x) > 1 and x.std() > 0 else 0.0


def table(R: pd.DataFrame, lo: str, hi: str, ref: str = "v2rb", n_last: int | None = None) -> pd.DataFrame:
    daily = R.groupby(["mw", "variant", "day"])["pnl"].sum().unstack("day").fillna(0.0)
    rows = []
    for mw in sorted(R["mw"].unique()):
        base = daily.loc[(mw, ref)]
        base = base[(base.index >= lo) & (base.index <= hi)]
        for v in daily.loc[mw].index:
            x = daily.loc[(mw, v)][base.index]
            d = x - base
            row = {"mw": mw, "variant": v, "days": len(x), "pnl": round(x.sum()), "diff": round(d.sum()),
                   "t": round(tstat(d), 2), "worst_day": round(x.min()), "worst_diff": round(d.min())}
            if n_last:
                dl = d.tail(n_last)
                row |= {f"diff_{n_last}d": round(dl.sum()), f"t_{n_last}d": round(tstat(dl), 2)}
            rows.append(row)
    return pd.DataFrame(rows)


def resid() -> None:
    E = pd.read_parquet(OUT / "live_resid.parquet")
    g = E.groupby("hour")
    print(pd.DataFrame({"mean_v2r": g["r_v2r"].mean().round(1), "t_v2r": g["r_v2r"].apply(tstat).round(2),
                        "mean_v2rb": g["r_v2rb"].mean().round(1), "t_v2rb": g["r_v2rb"].apply(tstat).round(2),
                        "n": g.size()}).to_string())
    E["block"] = E["hour"] // 6
    E["dev"] = E["r_v2rb"] - E.groupby("day")["r_v2rb"].transform("mean")
    b = E.groupby(["day", "block"])[["r_v2rb", "dev"]].mean().reset_index().groupby("block")
    print("\nblock (day means): r_v2rb mean/t, profile dev (minus day mean) mean/t")
    print(pd.DataFrame({"r": b["r_v2rb"].mean().round(1), "t": b["r_v2rb"].apply(tstat).round(2),
                        "dev": b["dev"].mean().round(1), "t_dev": b["dev"].apply(tstat).round(2)}).to_string())
    # first half vs second half stability of the profile deviation
    days = sorted(E["day"].unique())
    h1 = E[E["day"].isin(days[:len(days) // 2])].groupby("block")["dev"].mean()
    h2 = E[E["day"].isin(days[len(days) // 2:])].groupby("block")["dev"].mean()
    print("dev by half:", h1.round(1).to_dict(), h2.round(1).to_dict())


def main() -> None:
    w = sys.argv[1] if len(sys.argv) > 1 else "live"
    if w == "resid":
        return resid()
    if w == "live":
        R = pd.read_parquet(OUT / "live_replay.parquet")
        print(table(R, "2025-01-05", "2099").sort_values(["mw", "diff"]).to_string(index=False))
    else:
        R = pd.read_parquet(OUT / "hist_eval.parquet")
        print(table(R, "2023-07-01", "2099", n_last=90).sort_values(["mw", "diff"]).to_string(index=False))


if __name__ == "__main__":
    main()
