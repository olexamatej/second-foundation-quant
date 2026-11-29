"""Round 2: hourly + day frame 2023-01..2027-12-09 for the sell-day anatomy refresh.

Sources (disk only, no API, no VM):
  - pre-r3 rows (archive 2023-24, r1, r2): /tmp/sell_anat/hours.parquet from round 1 (build.py), unchanged.
  - r3 rows: data/mirror/r3.csv (krejzac mirror, full R3 analysis CSV, settled to 2027-12-10 11:00):
    market, gate forecasts (4 providers, DA view), thermal announcement, team.net_energy_mwh (our filled net), team.pnl_eur.
  - pre-tilt traded S for r3: /tmp/sell_anat2/base.parquet = round-1 prep.py re-run on the (stale) /tmp/sf_r3x logs,
    S to 2027-09-22. After that S is missing (no Ŝ log off the VM); the r3 tail uses logged net as base book.
  - krejzac labels / team day PnL: data/krejzac/days/*.json (to 2027-12-11).
Writes /tmp/sell_anat2/hours.parquet, /tmp/sell_anat2/days.parquet.
"""
import glob, json
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path("/home/dev/projects/personal/second-foundation-quant")
TMP = Path("/tmp/sell_anat2")
R3 = pd.Timestamp("2026-11-23", tz="UTC")

old = pd.read_parquet("/tmp/sell_anat/hours.parquet")
old = old[old.t < R3]
c = pd.read_csv(ROOT / "data/mirror/r3.csv", low_memory=False)
c = c[c["realised_available"] == True].copy()  # noqa: E712
n = pd.DataFrame(dict(t=pd.to_datetime(c.delivery_utc, utc=True), da=c["market.day_ahead_price_eur_mwh"],
                      rt=c["market.realised_price_eur_mwh"], y=c["market.spread_eur_mwh"],
                      th=c["forecasts.thermal.announced_mw"], q_us=c["team.net_energy_mwh"].fillna(0.0),
                      pnl_us=c["team.pnl_eur"], dom=c["dominant_driver"]))
for g in ("wind", "solar", "load"):
    F = np.array([json.loads(s) for s in c[f"forecasts.{g}.forecasters_mw"]], float)
    W = np.array([json.loads(s) for s in c[f"forecasts.{g}.da_weights"]], float)
    n[f"{g}_m"], n[f"{g}_sd"], n[f"{g}_dav"] = F.mean(1), F.std(1), (F * W).sum(1)
    n[f"{g}_err"] = c[f"forecasts.{g}.error_mw"].to_numpy()           # realised - DA view (ex post, anatomy only)
    n[f"{g}_imp"] = c[f"forecasts.{g}.implied_spread_eur_mwh"].to_numpy()  # ex post component
    if g == "load":
        n["load_forecaster_2"] = F[:, 1]
n["th_imp"] = c["forecasts.thermal.implied_spread_eur_mwh"].to_numpy()
n["day"], n["h"] = n.t.dt.strftime("%Y-%m-%d"), n.t.dt.hour
# overlap check vs round-1 frame (built from rd caches) on r3 days it had
o3 = pd.read_parquet("/tmp/sell_anat/hours.parquet"); o3 = o3[o3.t >= R3]
chk = n.merge(o3[["t", "y", "wind_m", "q_us"]], on="t", suffixes=("", "_o"))
print(f"overlap with round-1 r3 rows: n {len(chk)}, max|dy| {np.abs(chk.y - chk.y_o).max():.4f}, "
      f"max|dwind| {np.abs(chk.wind_m - chk.wind_m_o).max():.3f}, corr q {np.corrcoef(chk.q_us, chk.q_us_o)[0, 1]:.4f}")
B = pd.read_parquet(TMP / "base.parquet")[["t", "S"]].dropna()
n = n.merge(B, on="t", how="left")
m = pd.concat([old.drop(columns=["z", "sh", "jw"]), n], ignore_index=True)
m["t"] = pd.to_datetime(m.t, utc=True)
m = m.sort_values("t").reset_index(drop=True)

# wind jump z and shape14 (D-15..D-2), as round 1 / prep.py
key = m.set_index(["day", "h"]).wind_m
key = key[~key.index.duplicated()]
z = {}
for d in m.day.unique():
    prev = str((pd.Timestamp(d) - pd.Timedelta(days=1)).date())
    x0, x1 = key.get((d, 0)), key.get((prev, 23))
    z[d] = (x0 - x1 - 300) / 2300 if x0 is not None and x1 is not None and np.isfinite(x0) and np.isfinite(x1) else np.nan
m["z"] = m.day.map(z)
P = m.pivot_table(index="day", columns="h", values="y", aggfunc="first"); P.index = pd.to_datetime(P.index)
Rr = P.sub(P.mean(1), axis=0)[P.notna().sum(1) >= 20]
SH = {}
for d0 in pd.to_datetime(m.day.unique()):
    w_ = Rr[(Rr.index >= d0 - pd.Timedelta(days=15)) & (Rr.index < d0 - pd.Timedelta(days=1))]
    SH[d0] = w_.mean() if len(w_) >= 7 else None
m["sh"] = [float(SH[pd.Timestamp(d)][h]) if SH[pd.Timestamp(d)] is not None and np.isfinite(SH[pd.Timestamp(d)][h])
           else 0.0 for d, h in zip(m.day, m.h)]
m["jw"] = np.where(m.h < 12, 1.0, np.where(m.h < 18, 0.5, 0.0))
m.to_parquet(TMP / "hours.parquet")

# day table: krejzac label rule (|sum y| / sum |y| >= 0.8 over 24 h), krejzac labels + team PnL where available
g = m.groupby("day")
D = pd.DataFrame(dict(nh=g.size(), sy=g.y.sum(), say=m.y.abs().groupby(m.day).sum(), ym=g.y.mean()))
D = D[D.nh == 24]
r = D.sy / D.say
D["lab"] = np.where(r <= -0.8, "sell", np.where(r >= 0.8, "buy", "mixed"))
D["per"] = pd.cut(pd.to_datetime(D.index), [pd.Timestamp(x) for x in
                  ("2022-12-31", "2024-12-31", "2025-07-30", "2026-11-22", "2027-04-04", "2027-06-30", "2027-09-22", "2028-01-01")],
                  labels=["arch", "r1", "r2", "r3a", "r3b", "r3c", "r3d"])
K = {}
for f in sorted(glob.glob(str(ROOT / "data/krejzac/days/*.json"))):
    d = json.load(open(f))
    if not d.get("complete"):
        continue
    tm = {t["team_name"]: t for t in d["teams"]}
    us = [t for t in d["teams"] if t.get("is_us")]
    K[d["day"]] = dict(kreg=d["regime"], els=tm.get("Els Quantre Fantàstics", {}).get("pnl_eur"),
                       meow=tm.get("Meow", {}).get("pnl_eur"),
                       els_mw=tm.get("Els Quantre Fantàstics", {}).get("implied_avg_mw"),
                       meow_mw=tm.get("Meow", {}).get("implied_avg_mw"),
                       us_k=us[0]["pnl_eur"] if us else None, us_mw=us[0].get("implied_avg_mw") if us else None)
D = D.join(pd.DataFrame(K).T)
kk = D.kreg.notna()
mp = {"one_sided_sell": "sell", "one_sided_buy": "buy", "mixed": "mixed"}
print(f"label rule vs krejzac: {(D.lab[kk] == D.kreg[kk].map(mp)).sum()}/{kk.sum()} days")
D.to_parquet(TMP / "days.parquet")
print(D.groupby("per", observed=True).lab.value_counts().unstack().to_string())
print("last full day", D.index.max(), "| S coverage r3:", m[m.t >= R3].groupby(m.t.dt.to_period("M")).S.apply(lambda s: s.notna().mean()).round(2).to_dict())
