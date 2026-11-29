"""Quick gate-legal screen: what predicts the day-mean spread (06-23) on the days the leaders out-earn us (solar days)?
Features: provider-mean solar forecast level (brief), D-2 day-mean solar error / spread (settled before gate)."""
import glob, json, sys
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE)); import load
r2 = pd.concat([pd.read_csv(f, low_memory=False) for f in sorted(glob.glob(str(ROOT / "data/live180_incr/r2_*.csv")))])
def arr(s): return np.array([np.mean(json.loads(x)) if isinstance(x, str) else np.nan for x in s])
r2 = pd.DataFrame({"t": pd.to_datetime(r2.delivery_utc, utc=True), "y": r2["market.spread_eur_mwh"],
                   "sfc": arr(r2["forecasts.solar.forecasters_mw"]), "wfc": arr(r2["forecasts.wind.forecasters_mw"]),
                   "serr": r2["forecasts.solar.error_mw"], "werr": r2["forecasts.wind.error_mw"]})
r3 = load.hourly(); r3 = r3[r3.settled]
f = load.hourly()  # need solar forecasters: reload raw
rows = []
for fn in sorted((HERE / "cache").glob("r3_*.json")):
    for r in json.loads(fn.read_text()):
        fc = r.get("forecasts") or {}
        rows.append(dict(t=pd.Timestamp(r["delivery_utc"]), y=(r.get("market") or {}).get("spread_eur_mwh"),
                         sfc=np.mean((fc.get("solar") or {}).get("forecasters_mw") or [np.nan]),
                         wfc=np.mean((fc.get("wind") or {}).get("forecasters_mw") or [np.nan]),
                         serr=(fc.get("solar") or {}).get("error_mw"), werr=(fc.get("wind") or {}).get("error_mw")))
d = pd.concat([r2, pd.DataFrame(rows)]).dropna(subset=["y"]).drop_duplicates("t", keep="last")
d["day"], d["h"] = d.t.dt.floor("D").dt.tz_localize(None), d.t.dt.hour
x = d[d.h >= 6].groupby("day").agg(y=("y", "mean"), sfc=("sfc", "mean"), wfc=("wfc", "mean"), serr=("serr", "mean"), werr=("werr", "mean"))
x = x.asfreq("D")
for c in ["y", "serr", "werr"]: x[c + "_l2"] = x[c].shift(2)  # D-2 complete before the D-1 12:00 gate
for c in ["sfc", "wfc"]: x[c + "_dev"] = x[c] - x[c].shift(2).rolling(14, min_periods=7).mean()
P = {"r2": ("2025-07-31", "2026-11-22"), "r3 hist": ("2026-11-23", "2027-04-30"), "May-Jun": ("2027-05-01", "2027-06-30")}
out = []
for c in ["y_l2", "serr_l2", "werr_l2", "sfc_dev", "wfc_dev"]:
    s = []
    for n, (a, b) in P.items():
        z = x.loc[a:b, ["y", c]].dropna(); r = z.corr().iloc[0, 1]
        s.append(f"{n} corr {r:+.2f} (n {len(z)}, t {r*np.sqrt(len(z)-2)/np.sqrt(1-r*r):+.1f})")
    out.append(f"{c:9s} " + " | ".join(s))
txt = "\n".join(out); print(txt); (HERE / "solar_screen.txt").write_text(txt + "\n")
