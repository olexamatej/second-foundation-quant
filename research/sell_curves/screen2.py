"""Round 2 signal screen of the curve-implied DA move (feats2.py) against day D's spread, the SELL label and our PnL.
  y_D (mean 06-23) ~ shm + x_D ; hourly y_h ~ S_h + x_h ; SELL AUC ; validation corr(x, DA_D - DA_{D-1}).
x variants: impA (ren+load shift), impB (+thermal), lin (slope*dnet), nonlin (impA-lin), each day-mean 06-23 and
trailing-60-day z-score (past days only, gate-legal).
  .venv/bin/python -I research/sell_curves/screen2.py > research/sell_curves/out2_screen.txt
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, pandas as pd
from common2 import hourly, era, TMP

m = hourly(); m.to_parquet(TMP / "hourly.parquet")
C = pd.read_parquet(TMP / "cimp.parquet")
m = m.merge(C[["t", "impA", "impB", "lin", "nonlin", "cp1"]], on="t", how="left")
m.to_parquet(TMP / "hourly_c.parquet")
print(f"hourly {len(m)} days {m.day.nunique()} {m.day.min()}..{m.day.max()}; with curve feature {m.impA.notna().sum()} h")
V = ["impA", "impB", "lin", "nonlin"]
d6 = m[m.h >= 6]
dm = d6.groupby("day").agg(y=("y", "mean"), shm=("S", "mean"), hasS=("hasS", "first"), **{v: (v, "mean") for v in V})
dm["nC"] = d6.groupby("day").impA.count()
for v in V:
    dm.loc[dm.nC < 16, v] = np.nan
K = pd.read_parquet(TMP / "krejzac.parquet").set_index("day")
y24 = m.groupby("day").y.agg(lambda s: abs(s.sum()) / s.abs().sum()); ms = m.groupby("day").y.mean()
dm["sell"] = (y24 >= 0.8) & (ms < 0)                      # exact krejzac rule (1075/1075 agreement)
dm["kreg"] = K.regime.reindex(dm.index)
dm.index = pd.to_datetime(dm.index)
full = dm.asfreq("D")
for v in V:
    mu = full[v].shift(1).rolling(60, min_periods=30).mean(); sd = full[v].shift(1).rolling(60, min_periods=30).std()
    dm[v + "_z"] = ((full[v] - mu) / sd).reindex(dm.index)
dm["era"] = [era(d) for d in dm.index]
dm.to_parquet(TMP / "days2.parquet")
k = dm.kreg.notna()
print(f"SELL rule vs krejzac label: {(dm.sell[k] == (dm.kreg[k] == 'one_sided_sell')).mean():.4f} (n {k.sum()})")

# validation: does impA predict the actual DA change?
da = m.pivot_table(index="day", columns="h", values="da" if "da" in m else "y")
H = m.copy()
if "da" not in m:
    import importlib.util
    sp = importlib.util.spec_from_file_location("rc", Path(__file__).resolve().parents[2] / "research/rhat_mm_verify/reclear.py")
    rc = importlib.util.module_from_spec(sp); sp.loader.exec_module(rc)
    import glob
    A = pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(str(Path(__file__).resolve().parents[2] / "data/history/*/prices_hourly/*.parquet")))])
    DAx = pd.concat([pd.Series(A.day_ahead_price_eur_mwh.to_numpy(float), index=pd.to_datetime(A.delivery_utc, utc=True)),
                     rc.frame().set_index("delivery_utc").da])
    DAx = DAx[~DAx.index.duplicated(keep="last")]
    H["da"] = H.t.map(DAx)
H["dda"] = H.da - H.cp1
ok = H[["dda", "impA", "lin"]].dropna()
print(f"validation hourly corr(DA_D - cp_D-1, impA) {ok.dda.corr(ok.impA):+.3f}, with lin {ok.dda.corr(ok.lin):+.3f}, n {len(ok)}")
for e in ("hist", "r1", "r2", "r3"):
    o = H[[era(d) == e for d in H.day]][["dda", "impA"]].dropna()
    print(f"   {e}: corr {o.dda.corr(o.impA):+.3f}  slope {np.polyfit(o.impA, o.dda, 1)[0]:+.2f}  n {len(o)}")


def ols(df, xs, yv="y"):
    d = df[[yv] + xs].dropna()
    X = np.c_[np.ones(len(d)), d[xs].to_numpy()]; Y = d[yv].to_numpy()
    b = np.linalg.lstsq(X, Y, rcond=None)[0]; e = Y - X @ b
    cov = np.linalg.inv(X.T @ X) * (e @ e) / (len(d) - X.shape[1])
    return b, b / np.sqrt(np.diag(cov)), len(d)


def auc(s, lab):
    d = pd.DataFrame(dict(s=s, l=lab)).dropna()
    if d.l.sum() < 3:
        return np.nan
    r = d.s.rank(); n1 = d.l.sum(); n0 = len(d) - n1
    return (r[d.l.astype(bool)].sum() - n1 * (n1 + 1) / 2) / (n1 * n0)


ERAS = [("hist 23-07..24", (dm.era == "hist") & dm.hasS), ("r1+r2 05-17..", dm.era.isin(["r1", "r2"])),
        ("r3 all ..09-22", dm.era == "r3"), ("r3 May-Jun", (dm.index >= "2027-05-01") & (dm.index < "2027-07-01")),
        ("r3 07-01..09-22", dm.index >= "2027-07-01")]
print("\nDay: y ~ shm + x (x per 1 sd) | coef(t) | AUC of -x for SELL (high implied DA -> SELL)")
for v in V + [v + "_z" for v in V]:
    line = f"{v:10s}"
    for nm, sel in ERAS:
        d = dm[sel].copy(); d["xs"] = d[v] / d[v].std()
        b, tt, n = ols(d, ["shm", "xs"])
        line += f" | {nm[:14]:14s} {b[2]:+5.1f}({tt[2]:+4.1f}) AUC {auc(-d[v], d.sell):.2f}"
    print(line)
print("\nHourly: y_h ~ S_h + x_h (x per 1 sd), hours 06-23")
mh = m[(m.h >= 6)].copy(); mh["era"] = [era(d) for d in mh.day]
for v in ("impA", "nonlin"):
    line = f"{v:8s}"
    for nm, sel in (("hist", (mh.era == "hist") & mh.hasS), ("r1r2", mh.era.isin(["r1", "r2"])), ("r3", mh.era == "r3")):
        d = mh[sel].copy(); d["xs"] = d[v] / d[v].std()
        b, tt, n = ols(d, ["S", "xs"])
        line += f" | {nm} {b[2]:+5.2f}({tt[2]:+4.1f}) n{n}"
    print(line)
print("\nSELL vs non-SELL day means of impA (EUR/MWh), shm:")
for nm, sel in ERAS:
    d = dm[sel]
    print(f"  {nm:18s} SELL n{int(d.sell.sum()):3d} impA {d[d.sell].impA.mean():+6.2f} shm {d[d.sell].shm.mean():+6.2f} | other "
          f"impA {d[~d.sell].impA.mean():+6.2f} shm {d[~d.sell].shm.mean():+6.2f}")
