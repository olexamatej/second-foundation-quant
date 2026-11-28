"""Summarise research/drift_fix/out (history) and live_replay.parquet: variant vs v2r, paired daily t, by window.

  .venv/bin/python research/drift_fix/analyze.py [live|hist]
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

OUT = Path(__file__).parent


def tstat(x: pd.Series) -> float:
    return float(x.mean() / x.std(ddof=1) * np.sqrt(len(x))) if len(x) > 1 and x.std() > 0 else 0.0


def table(R: pd.DataFrame, windows: dict[str, tuple[str, str]], ref: str = "v2r") -> None:
    daily = R.groupby(["mw", "variant", "day"])["pnl"].sum().unstack("day").fillna(0.0)
    pd.set_option("display.width", 250)
    for wname, (lo, hi) in windows.items():
        rows = []
        for mw in sorted(R["mw"].unique()):
            base = daily.loc[(mw, ref)]
            base = base[(base.index >= lo) & (base.index <= hi)]
            for v in daily.loc[mw].index:
                x = daily.loc[(mw, v)][base.index]
                d = x - base
                rows.append({"mw": mw, "variant": v, "days": len(x), "pnl": round(x.sum()), "diff": round(d.sum()),
                             "t": round(tstat(d), 2), "win%": round((d > 0).mean() * 100), "worst_day": round(x.min()),
                             "worst_diff": round(d.min())})
        print(f"\n== {wname} {lo}..{hi}  (diff/t vs {ref}) ==")
        print(pd.DataFrame(rows).to_string(index=False))


def per_quarter(R: pd.DataFrame, variant: str) -> None:
    daily = R.groupby(["mw", "variant", "day"])["pnl"].sum().unstack("day").fillna(0.0)
    q = pd.PeriodIndex(pd.to_datetime(daily.columns), freq="Q").astype(str)
    out = {}
    for mw in sorted(R["mw"].unique()):
        d = (daily.loc[(mw, variant)] - daily.loc[(mw, "v2r")]).groupby(q)
        out[f"{mw:g}MW"] = d.agg(lambda s: f"{s.sum():+.0f} (t{tstat(s):+.1f})")
    print(f"\nper quarter {variant} − v2r:\n" + pd.DataFrame(out).to_string())


def main() -> None:
    which = sys.argv[1] if len(sys.argv) > 1 else "live"
    if which == "live":
        R = pd.read_parquet(OUT / "live_replay.parquet")
        sh = R[(R["mw"] == 20)].groupby(["variant", "day"])["shift"].first().unstack("variant")
        print("shift by day:\n", sh.round(1).to_string())
        e = R[(R["mw"] == 20)].groupby(["variant", "day"]).apply(lambda g: (g["spread"] - g["s_hat"]).mean()).unstack("variant")
        print("\nmean err (spread − Ŝ) over days:", e.mean().round(2).to_dict())
        print("RMSE hourly:", R[R["mw"] == 20].groupby("variant").apply(
            lambda g: np.sqrt(((g["spread"] - g["s_hat"]) ** 2).mean())).round(2).to_dict())
        table(R, {"tune ≤02-10": ("2025-01-05", "2025-02-10"), "holdout 02-11+": ("2025-02-11", "2099"),
                  "all live": ("2025-01-05", "2099")})
        W = {"tune ≤02-10": ("2025-01-05", "2025-02-10"), "holdout 02-11+": ("2025-02-11", "2099"), "all live": ("2025-01-05", "2099")}
        table(R[R["variant"].isin(["v2rd", "v2rb"])], W, ref="v2rd")
    else:
        R = pd.concat([pd.read_parquet(f) for f in sorted((OUT / "out").glob("h_*.parquet"))], ignore_index=True)
        table(R, {"history": ("2023-07-01", "2024-12-31")})
        for v in sys.argv[2:] or ["k0.5_hl10"]:
            per_quarter(R, v)


if __name__ == "__main__":
    main()
