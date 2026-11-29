"""Round 2 feature: curve-implied DA move for day D, from the released D-1 curve shifted by the gate forecast change.

For target day D, hour h (gate D-1 12:00):
  base curve  = released DA curve of X = D-1, hour h (served with the round that clears D-1, i.e. at the D-2 12:00 gate;
                gate-legal at D-1 12:00). Archive 2023-24 curves are pre-game history (always known).
  shift       = provider-mean forecast of D minus provider-mean forecast of D-1 (both gate forecasts, known at D-1 12:00):
                supply += dWind + dSolar (variant B also + dThermal_announced), demand += dLoad.
  cpimp_h     = clear(p, S + dRen, D + dLoad);  impd_h = cpimp_h - cp(D-1,h)  (the curve-implied DA change)
  lin_h       = linear version: local slope of D-1 at clearing (+-100 MW) * (dLoad - dRen) / 100
  nonlin_h    = impd_h - lin_h  (pure merit-order steepness/convexity part)
Fundamentals: archive prices_hourly (2023-24) + /tmp/sfrefit rd_* outlook via rhat_mm_verify.frame() (2025-01..2027-12).
Output /tmp/sell_curves2/cimp.parquet (hourly). No network.
  .venv/bin/python -I research/sell_curves/feats2.py
"""
import glob, importlib.util, json, sys
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path("/home/dev/projects/personal/second-foundation-quant")
sys.path.insert(0, str(ROOT))
from bot.impact import clear  # noqa: E402
TMP = Path("/tmp/sell_curves2")
sp = importlib.util.spec_from_file_location("rc", ROOT / "research/rhat_mm_verify/reclear.py")
rc = importlib.util.module_from_spec(sp); sp.loader.exec_module(rc)


def fund(df):
    out = pd.DataFrame({"t": pd.to_datetime(df.delivery_utc, utc=True)})
    for g in ("wind", "solar", "load"):
        out[g] = df[[f"{g}_forecaster_{i}" for i in range(1, 5)]].astype(float).mean(1).to_numpy()
    out["th"] = df.thermal_announced_mw.astype(float).to_numpy()
    return out


A = pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(str(ROOT / "data/history/*/prices_hourly/*.parquet")))])
FU = pd.concat([fund(A), fund(rc.frame())]).drop_duplicates("t", keep="last").set_index("t").sort_index()
print("fundamentals", FU.index.min(), FU.index.max(), len(FU))

curves = {}   # t -> (p, S, D)
for f in sorted(glob.glob(str(ROOT / "data/history/*/day_ahead_curves/*.parquet"))):
    d = pd.read_parquet(f).sort_values(["delivery_utc", "price_eur_mwh"])
    for t, g in d.groupby("delivery_utc"):
        curves[pd.Timestamp(t).tz_convert("UTC")] = (g.price_eur_mwh.to_numpy(float), g.cumulative_supply_mw.to_numpy(float),
                                                     g.cumulative_demand_mw.to_numpy(float))
files = {}
for f in sorted(glob.glob(str(ROOT / "data/orders_decode/curves/curves_*.json"))) + \
        sorted(glob.glob(str(ROOT / "data/sf_shadow/curves/curves_*.json"))):
    files[Path(f).stem.split("_")[1]] = f
for day, f in sorted(files.items()):
    for pr in json.loads(Path(f).read_text())["products"]:
        curves[pd.Timestamp(pr["delivery_start"]).tz_convert("UTC")] = (
            np.asarray(pr["price_eur_mwh"], float), np.asarray(pr["cumulative_supply_mw"], float),
            np.asarray(pr["cumulative_demand_mw"], float))
print("curve hours", len(curves), min(curves), max(curves))

rows = []
for t1, (p, S, D) in curves.items():
    t = t1 + pd.Timedelta(days=1)           # target hour on day D = X + 1
    if t not in FU.index or t1 not in FU.index:
        continue
    a, b = FU.loc[t], FU.loc[t1]
    dren = (a.wind - b.wind) + (a.solar - b.solar); dld = a.load - b.load; dth = a.th - b.th
    if not np.all(np.isfinite([dren, dld])):
        continue
    cp1 = clear(p, S, D)[0]
    if not np.isfinite(cp1):
        continue
    cA = clear(p, S + dren, D + dld)[0]
    cB = clear(p, S + dren + (dth if np.isfinite(dth) else 0.0), D + dld)[0]
    sl = 0.5 * (clear(p, S, D + 100)[0] - clear(p, S + 100, D)[0])
    rows.append(dict(t=t, cp1=cp1, impA=cA - cp1, impB=cB - cp1, lin=sl * (dld - dren) / 100.0, dnet=dld - dren, sl100=sl))
C = pd.DataFrame(rows).sort_values("t")
C["day"], C["h"] = C.t.dt.strftime("%Y-%m-%d"), C.t.dt.hour
C["nonlin"] = C.impA - C.lin
C.to_parquet(TMP / "cimp.parquet")
print(C.shape, C.day.min(), C.day.max())
print(C[["impA", "impB", "lin", "nonlin", "dnet", "sl100"]].describe().round(2).to_string())
print("corr impA~lin", C.impA.corr(C.lin).round(3), " impA~dnet", C.impA.corr(C.dnet).round(3))
