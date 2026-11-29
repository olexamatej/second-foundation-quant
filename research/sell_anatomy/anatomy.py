"""Anatomy of the sell-day loss: leg PnL by day label (linear, all periods), MM-centre decomposition (re-clear rows),
realised spread components (krejzac) vs their gate counterparts on sell days."""
import glob, json
import numpy as np, pandas as pd
ROOT = "/home/dev/projects/personal/second-foundation-quant/"
m = pd.read_parquet("/tmp/sell_anat/hours.parquet"); D = pd.read_parquet("/tmp/sell_anat/days.parquet")
F = pd.read_parquet("/tmp/sell_anat/feat.parquet")
m = m[m.groupby("day").y.transform("count") == 24].copy()
m["lab"], m["per"] = m.day.map(D.lab), m.day.map(D.per).astype(str)
m.loc[m.day >= "2027-04-05", "per"] = "r3b"; m.loc[(m.per == "r3"), "per"] = "r3a"
S = np.where(m.h < 6, 0.0, m.S.fillna(0.0)); z = m.z.fillna(0)
m["qS"], m["qSh"] = np.where(m.h < 6, 0, 0.641 * S), np.where(m.h < 6, 0, 2 * m.sh)
m["qJ"] = np.where(m.h < 6, 40 * z, 80 * z * m.jw)
pd.set_option("display.width", 250)
print("== 1. linear leg PnL q_leg*y (EUR/day, unclipped, no impact) and mean MW by period x label")
print("   periods: arch 2023-24 (S from 2023-07), r1, r2, r3a 11-23..04-04, r3b 04-05..latest")
rows = []
for (p, l), x in m.groupby(["per", "lab"]):
    nd = x.day.nunique()
    r = dict(per=p, lab=l, days=nd)
    for leg in ("qS", "qSh", "qJ"):
        r[leg + "_eur"] = (x[leg] * x.y).sum() / nd; r[leg + "_mw"] = x[leg].mean()
    r["us_eur"] = (x.q_us * x.y).sum() / nd if p != "arch" else np.nan
    r["us_mw"] = x.q_us.mean() if p != "arch" else np.nan
    rows.append(r)
T = pd.DataFrame(rows).set_index(["per", "lab"]).reindex(["arch", "r1", "r2", "r3a", "r3b"], level=0)
print(T.round(1).to_string())

print("\n== 2. why the legs are long on sell days: gate inputs by label (means), all periods pooled and r3")
cols = ["shm", "jz", "fd_wind", "fd_solar", "fd_net", "wind_lvl", "solar_lvl", "nl_lvl", "th", "dth", "da1", "da_tr", "y2", "sh2", "sd_wind"]
F["lab"] = D.lab.reindex(F.index)
print(F.groupby("lab")[cols].mean().round(3).to_string())
print("r3:"); print(F[F.per == "r3"].groupby("lab")[cols].mean().round(3).to_string())
# shape leg: shape14 sign vs realised hour shape on sell days
x = m[m.h >= 6]
print("\nshape leg: mean shape14 (EUR) by hour block & label (r3) vs realised (y - day mean)")
x = x.assign(blk=pd.cut(x.h, [5, 9, 15, 20, 23], labels=["06-09", "10-15", "16-20", "21-23"]),
             ydm=x.y - x.groupby("day").y.transform("mean"))
r3 = x[x.per.isin(["r3a", "r3b"])]
print(r3.groupby(["lab", "blk"], observed=True)[["sh", "ydm", "y"]].mean().unstack(0).round(1).to_string())

# 3. realised components (krejzac) on sell days vs gate counterpart
K = []
for f in sorted(glob.glob(ROOT + "data/krejzac/days/*.json")):
    d = json.load(open(f))
    if not d.get("complete"):
        continue
    for h in d["hours"]:
        c = h.get("spread_components_eur_mwh") or {}
        K.append(dict(day=d["day"], h=h["hour_utc"], **{k: c.get(k) for k in ("wind", "solar", "load", "thermal", "residual")}))
K = pd.DataFrame(K).groupby("day")[["wind", "solar", "load", "thermal", "residual"]].mean()
K["lab"], K["per"] = D.lab.reindex(K.index), D.per.reindex(K.index).astype(str)
print("\n== 3. realised spread components, day mean EUR/MWh (krejzac, r1..r3) by label")
print(K.groupby(["per", "lab"])[["wind", "solar", "load", "thermal", "residual"]].mean().round(1).to_string())
# share of sell days whose dominant (most negative) component is X
s = K[K.lab == "sell"]
dom = s[["wind", "solar", "load", "thermal", "residual"]].idxmin(axis=1)
print("dominant negative component on sell days:", dom.value_counts(normalize=True).round(2).to_dict())
print("r3 only:", dom[s.per == "r3"].value_counts(normalize=True).round(2).to_dict())
# gate counterpart for fundamental components: corr of realised wind component with gate fd_wind / jz across days
J = K.join(F[["fd_wind", "fd_solar", "jz", "shm", "th", "dth"]])
for per in ("r1", "r2", "r3"):
    j = J[J.per == per]
    print(f"  {per}: corr(R_wind, fd_wind) {j.wind.corr(j.fd_wind):+.2f}  corr(R_solar, fd_solar) {j.solar.corr(j.fd_solar):+.2f}"
          f"  corr(R_thermal, dth) {j.thermal.corr(j.dth):+.2f}  corr(R_res, shm) {j.residual.corr(j.shm):+.2f}"
          f"  corr(R_wind, jz) {j.wind.corr(j.jz):+.2f}")
