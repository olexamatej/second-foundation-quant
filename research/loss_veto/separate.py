"""Worst-N vs rest on gate-known features, plus Spearman with PnL, |move| and wrong-side.

Usage: python3 research/loss_veto/separate.py <feat.csv> [N=10]
"""
import sys, pandas as pd, numpy as np
from scipy import stats
df = pd.read_csv(sys.argv[1]); N = int(sys.argv[2]) if len(sys.argv) > 2 else 10
df["absmove"] = df.full_buy.abs()
df["wrong"] = (np.sign(df.net) * np.sign(df.full_buy) < 0).astype(int)
df["wknd"] = (df.dow >= 5).astype(int)

feats = [c for c in df.columns if c not in ("day", "pnl", "net", "gross", "full_buy", "regime", "driver", "strategy",
         "median", "absmove", "wrong", "spread_day") and df[c].dtype != object and df[c].notna().sum() > 100]
worst = df.nsmallest(N, "pnl")
rest = df.drop(worst.index)
res = []
for f in feats:
    a, b = worst[f].dropna(), rest[f].dropna()
    if len(a) < 5: continue
    u = stats.mannwhitneyu(a, b)
    z = stats.norm.isf(u.pvalue / 2) * np.sign(a.median() - b.median())
    s = df[[f, "pnl", "absmove", "wrong"]].dropna()
    res.append(dict(feat=f, worst_med=a.median(), rest_med=b.median(), mw_z=z,
                    rho_pnl=stats.spearmanr(s[f], s.pnl)[0], rho_abs=stats.spearmanr(s[f], s.absmove)[0],
                    rho_wrong=stats.spearmanr(s[f], s.wrong)[0]))
r = pd.DataFrame(res).sort_values("mw_z", key=abs, ascending=False)
pd.set_option("display.width", 200); pd.set_option("display.float_format", "{:.3g}".format)
print(f"n={len(df)} worst{N} sum={worst.pnl.sum():.0f} rest sum={rest.pnl.sum():.0f}; Bonferroni |z|>{stats.norm.isf(0.025/len(r)):.2f} for {len(r)} feats")
print(r.to_string(index=False))
print("\nworst days:"); print(worst[["day", "dow", "pnl", "net", "regime", "driver", "wind_dis_rel", "d_wind_mean", "spread_lag2", "strategy"]].to_string(index=False))
print("\nregime x wrong-side:"); print(df.groupby("regime").agg(n=("pnl", "size"), pnl=("pnl", "sum"), wrong=("wrong", "mean")))
print(df.groupby("driver").agg(n=("pnl", "size"), pnl=("pnl", "sum"), wrong=("wrong", "mean")))
