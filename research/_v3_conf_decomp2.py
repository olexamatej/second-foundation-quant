import sys
from pathlib import Path
import numpy as np, pandas as pd
D = Path("runs/research/v3_conf")
pd.set_option("display.width", 200)
for var in ("feeds", "nofeeds"):
    p = pd.read_parquet(D / f"pred_{var}.parquet"); p["delivery_utc"] = pd.to_datetime(p["delivery_utc"], utc=True)
    h = pd.read_parquet(D / f"settle_v2_{var}_180_1.parquet")
    x = h.merge(p.drop(columns=["delivery_day"]), on="delivery_utc")
    x["hour"] = x.delivery_utc.dt.hour; x["month"] = x.delivery_utc.dt.strftime("%Y-%m")
    x["err"] = x.spread - x.s_hat; x["abserr"] = x.err.abs()
    x["imp"] = x.pnl - x.pnl_noimp
    x["wrong"] = (np.sign(x.net) != np.sign(x.spread)) & (x.net.abs() > 0)
    tr = x[x.net.abs() > 0]
    print(f"\n===== {var} @180 MW n=1 =====")
    print("total", round(x.pnl.sum()), "no-impact", round(x.pnl_noimp.sum()), "impact cost", round(x.imp.sum()),
          "| wrong-side hours", round(tr.wrong.mean(), 3), "pnl on wrong", round(tr[tr.wrong].pnl.sum()), "right", round(tr[~tr.wrong].pnl.sum()))
    m = x.groupby("month").agg(pnl=("pnl", "sum"), noimp=("pnl_noimp", "sum"), imp=("imp", "sum"), mwh=("net", lambda s: s.abs().sum()),
                               rmse=("err", lambda e: np.sqrt((e**2).mean())), corr=("s_hat", lambda s: 0))
    m["corr"] = x.groupby("month").apply(lambda g: np.corrcoef(g.s_hat, g.spread)[0, 1])
    m["slope"] = x.groupby("month").apply(lambda g: (g.s_hat*g.spread).sum()/(g.s_hat**2).sum())
    print(m.round(2).to_string())
    for win, n in (("30d", 30), ("90d", 90)):
        days = sorted(x.delivery_day.unique())[-n:]
        w = x[x.delivery_day.isin(days)]
        print(f"\n--- last {win}: pnl {w.pnl.sum():.0f} noimp {w.pnl_noimp.sum():.0f} imp {w.imp.sum():.0f} rmse {np.sqrt((w.err**2).mean()):.1f} corr {np.corrcoef(w.s_hat,w.spread)[0,1]:.3f} slope {(w.s_hat*w.spread).sum()/(w.s_hat**2).sum():.3f}")
        print(w.groupby("hour").agg(pnl=("pnl", "sum"), imp=("imp", "sum"), mwh=("net", lambda s: s.abs().sum()), shat=("s_hat", "mean"), s=("spread", "mean"),
              corr=("s_hat", lambda s: np.corrcoef(s, w.loc[s.index, "spread"])[0, 1])).round(1).T.to_string())
        dd = w.groupby("delivery_day").pnl.sum().sort_values()
        print("worst days", dd.head(6).round().to_dict())
    # |Ŝ| bins, all OOS
    x["bin"] = pd.cut(x.s_hat.abs(), [0, 5, 10, 20, 40, 1e9])
    print("\n|Ŝ| bins (all):"); print(x.groupby("bin", observed=True).agg(n=("pnl", "size"), pnl=("pnl", "sum"), noimp=("pnl_noimp", "sum"), imp=("imp", "sum"),
          wrong=("wrong", "mean"), slope=("s_hat", lambda s: (s*x.loc[s.index,"spread"]).sum()/(s**2).sum())).round(2).to_string())
    # regimes
    for c in ("imb_wind", "imb_load", "imb_thermal", "returning_outage_mw"):
        if c not in x: continue
        x["q"] = pd.qcut(x[c].rank(method="first"), 5, labels=False)
        print(f"\nregime {c} (actual, ex post) quintile:"); print(x.groupby("q").agg(lo=(c, "min"), hi=(c, "max"), pnl=("pnl", "sum"), imp=("imp","sum"),
            rmse=("err", lambda e: np.sqrt((e**2).mean())), wrong=("wrong", "mean")).round(1).to_string())
    big = x[x.pnl < x.pnl.quantile(0.01)]
    print(f"\nworst 1% hours: n {len(big)} pnl {big.pnl.sum():.0f} ({big.pnl.sum()/x[x.pnl<0].pnl.sum():.0%} of all losses), mean|Ŝ| {big.s_hat.abs().mean():.1f} vs {x.s_hat.abs().mean():.1f}, mean|err| {big.abserr.mean():.0f}")
    print(" hours of worst1%:", big.hour.value_counts().head(8).to_dict())
    print(" months of worst1%:", big.month.value_counts().head(6).to_dict())
