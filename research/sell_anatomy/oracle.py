"""Upper bound (perfect sell-day knowledge) for the long cut, and OWN vs re-cleared master books on sell days by month."""
import numpy as np, pandas as pd
R = pd.read_parquet("/tmp/sell_anat/rows2.parquet"); D = pd.read_parquet("/tmp/sell_anat/days.parquet")
for nm in [c[:-2] for c in R.columns if c.endswith("|q")]:
    R[nm + "|pnl"] = R[nm + "|q"] * (R.rt - 0.02 * (R[nm + "|q"] - R.q_own) - R[nm + "|cp"])
d = R.groupby("day")[[c for c in R.columns if c.endswith("|pnl")]].sum(); d["lab"] = D.lab.reindex(d.index)
s = d[d.lab == "sell"]
print("== sell days, re-clear k .02, EUR/day by month (OWN = what traded; O = alpha .55 master; N = HEAD 2a9c2b4)")
print(s.groupby(s.index.str[:7])[["OWN|pnl", "O|pnl", "N|pnl"]].agg(["mean"]).round(0).assign(n=s.groupby(s.index.str[:7]).size()).to_string())
print("\n== oracle: long cut applied on exactly the sell days (EUR/day over all days in window; n days)")
for b in ("O", "N"):
    for v in ("b05", "b0", "q05", "q0"):
        inc = (d[b + v + "|pnl"] - d[b + "|pnl"]).where(d.lab == "sell", 0.0)
        mj = inc[(inc.index >= "2027-05-01") & (inc.index < "2027-07-01")]
        print(f"  {b}{v}: 04-05.. {inc.mean():+6.0f}/d  May-Jun {mj.mean():+6.0f}/d  per sell day {inc[d.lab=='sell'].mean():+6.0f}")
    # cost if applied on buy days by mistake
    inc = (d[b + "b05|pnl"] - d[b + "|pnl"])
    print(f"  {b}b05 per buy day {inc[d.lab=='buy'].mean():+6.0f}, per mixed day {inc[d.lab=='mixed'].mean():+6.0f}")
