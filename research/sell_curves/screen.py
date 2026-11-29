"""Signal screen: do curve-shape features of D-1 (and the D-1 minus D-2 change) predict day D's spread (day mean
06-23 y, beyond shm = day mean S_hat), the one-sided SELL label, and our own day PnL?
  .venv/bin/python -I research/sell_curves/screen.py > research/sell_curves/out_screen.txt
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, pandas as pd
from common import hourly, curve_days, era, FEATS, TMP

m = hourly(); m.to_parquet(TMP / "hourly.parquet")
F = curve_days()
dm = m[m.h >= 6].groupby("day").agg(y=("y", "mean"), shm=("S", "mean"), hasS=("hasS", "first"),
                                    neg=("y", lambda s: (s < 0).sum()))
dm["y24"] = m.groupby("day").y.mean()
dm["neg24"] = m.groupby("day").y.apply(lambda s: (s < 0).sum())
dm["pnl_us"] = (m.q_us * m.y).groupby(m.day).sum()
dm["net_us"] = m.groupby("day").q_us.sum()
K = pd.read_parquet(TMP / "krejzac.parquet").set_index("day")
dm = dm.join(K[["regime"]])
# archive proxy of the krejzac SELL label (fit on 2025+: neg24 >= 17 and mean spread <= -16)
dm["sell_px"] = (dm.neg24 >= 17) & (dm.y24 <= -16)
k = dm.regime.notna()
print(f"SELL proxy vs krejzac label (2025+, n {k.sum()}): agree {(dm.sell_px[k] == (dm.regime[k] == 'one_sided_sell')).mean():.3f}")
dm["sell"] = np.where(k, dm.regime == "one_sided_sell", dm.sell_px)
dm.index = pd.to_datetime(dm.index)
for f in FEATS:
    for s in ("_d", "_d_z", "_a_z"):
        c = f + s
        dm[c + "_l1"] = F[c].reindex(dm.index - pd.Timedelta(days=1)).values
        dm[c + "_l2"] = F[c].reindex(dm.index - pd.Timedelta(days=2)).values
        dm[c + "_ch"] = dm[c + "_l1"] - dm[c + "_l2"]
    dm[f + "_same"] = F[f + "_d"].reindex(dm.index).values   # same-day (NOT gate-legal), persistence check only
dm["era"] = [era(d) for d in dm.index]
dm.to_parquet(TMP / "days.parquet")
print("days", len(dm), dm.index.min().date(), dm.index.max().date(), "| with D-1 curve:", dm.cp_d_l1.notna().sum())

ERAS = [("hist 23-07..24", lambda x: (x.era == "hist") & x.hasS), ("r2 05-16..", lambda x: x.era.isin(["r1", "r2"])),
        ("r3 all", lambda x: x.era == "r3"), ("r3 May-Jun", lambda x: (x.index >= "2027-05-01") & (x.index < "2027-07-01")),
        ("r3 07-01..", lambda x: x.index >= "2027-07-01")]


def ols_t(y, X):
    X = np.c_[np.ones(len(y)), X]; b, *_ = np.linalg.lstsq(X, y, rcond=None)
    e = y - X @ b; s2 = e @ e / (len(y) - X.shape[1]); V = s2 * np.linalg.inv(X.T @ X)
    return b[-1], b[-1] / np.sqrt(V[-1, -1])


def auc(score, lab):
    s, l = np.asarray(score), np.asarray(lab, bool)
    if l.sum() == 0 or (~l).sum() == 0:
        return np.nan
    r = pd.Series(s).rank().values
    return (r[l].sum() - l.sum() * (l.sum() + 1) / 2) / (l.sum() * (~l).sum())


print("\nPersistence of curve features (corr X=D vs X=D-1, live days):")
L = dm[dm.era != "hist"]
print("  " + "  ".join(f"{f} {L[f + '_same'].corr(L[f + '_d_l1']):+.2f}" for f in FEATS))
print("\nper 1 sd of feature: b,t of y ~ shm + f | AUC(f -> SELL) | b,t of our PnL ~ f (live only)")
res = []
for f in FEATS:
    for v in ("_d_l1", "_d_z_l1", "_a_z_l1", "_d_z_ch"):
        c = f + v
        line = f"{c:16s}"
        for nm, sel in ERAS:
            x = dm[sel(dm)].dropna(subset=[c, "y", "shm"])
            if len(x) < 20:
                line += f" | {nm}: n<20"; continue
            fz = (x[c] - x[c].mean()) / x[c].std()
            b, t = ols_t(x.y.values, np.c_[x.shm.values, fz.values])
            a = auc(fz, x.sell)
            line += f" | {nm[:6]} {b:+5.1f} t{t:+5.1f} A{a:.2f}"
            res.append(dict(feat=c, era=nm, b=b, t=t, auc=a, n=len(x)))
        print(line)
pd.DataFrame(res).to_csv(TMP / "screen.csv", index=False)
print("\nshm alone AUC(SELL, lower shm -> sell):", " ".join(
    f"{nm}: {auc(-dm[sel(dm)].shm, dm[sel(dm)].sell):.2f} (sell {int(dm[sel(dm)].sell.sum())}/{int(sel(dm).sum())})" for nm, sel in ERAS))
