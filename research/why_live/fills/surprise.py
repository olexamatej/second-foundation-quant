"""Adverse-selection check with D̂ from v2rd_dhat.jsonl, else research/why_live/days_hourly.csv (v2 replay D̂)."""
from pathlib import Path
import numpy as np, pandas as pd
H = Path(__file__).resolve().parent
df = pd.read_csv(H / "fills_hourly.csv", parse_dates=["delivery_utc"])
dh = pd.read_csv(H.parent / "days_hourly.csv", usecols=["delivery_utc", "d_hat", "s_implied", "s_noext", "s_ext"], parse_dates=["delivery_utc"])
dh = dh.rename(columns={"d_hat": "d_hat_rep"})
df = df.merge(dh, on="delivery_utc", how="left")
both = df.dropna(subset=["d_hat", "d_hat_rep"])
print("overlap", len(both), "mean|diff|", (both.d_hat - both.d_hat_rep).abs().mean().round(2))
df["dh"] = df.d_hat.fillna(df.d_hat_rep)
a = df.dropna(subset=["dh"]).copy()
a["sur"] = a.da - a.dh
print("n with D̂", len(a), "by ver", a.ver.value_counts().to_dict())
for nm, d in [("all", a), ("v2", a[a.ver == "v2"]), ("v2rd/rb", a[a.ver.isin(["v2rd", "v2rb"])])]:
    b = np.polyfit(d.sur, d.spread, 1)
    print(f"{nm}: spread = {b[1]:.2f} + {b[0]:.3f}·(DA−D̂)  corr {np.corrcoef(d.sur, d.spread)[0,1]:.2f}  n={len(d)}")
a["q"] = pd.qcut(a.sur, 5)
print(a.groupby("q", observed=True).agg(n=("spread", "size"), spread=("spread", "mean"), buy_fill=("isfill", lambda x: x[a.loc[x.index, 'side'] == 'buy'].mean()),
      sell_fill=("isfill", lambda x: x[a.loc[x.index, 'side'] == 'sell'].mean())).round(2))
a["ss"] = np.where(a.sur > 0, "DA>D̂", "DA<D̂")
print(a.groupby(["side", "ss", "isfill"]).agg(n=("pot", "size"), pot=("pot", "sum"), mean_sgn_spread=("spread", lambda x: (x * a.loc[x.index, "sgn"]).mean()),
      hit=("pot", lambda x: (x > 0).mean())).round(1))
# does Ŝ (implied from limit) predict sign? s_hat_impl = lim_off + K*q ~ lim_off+0.39
a["s_abs"] = a.sgn * (a.price - a.dh) + 0.39
a["edge"] = a.sgn * a.spread
a["sb"] = pd.cut(a.s_abs, [-1e9, 0, 5, 10, 20, 40, 1e9])
print(a.groupby(["side", "sb"], observed=True).agg(n=("edge", "size"), edge=("edge", "mean"), fill=("isfill", "mean"), pnl=("pnl", "sum")).round(1))
