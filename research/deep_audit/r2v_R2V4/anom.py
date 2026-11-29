"""R2V4: daily load/solar anomaly z(D) exactly as sf_harness/strategies/load_solar_anom.py (_levels on each day's
gate outlook from /tmp/sfrefit_nh round data; refs D-7, D-14). Output /tmp/r2v_R2V4/anom.csv (day, z)."""
import glob, json, sys
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[3]; sys.path.insert(0, str(ROOT))
from sf_harness.strategies.load_solar_anom import _levels, LOAD_SCALE_MW, SOLAR_SCALE_MW, Z_CLIP
out_ = {}
for f in sorted(glob.glob("/tmp/sfrefit_nh/rd_*.json")):
    for o in json.load(open(f))["outlook"]:
        out_[pd.Timestamp(o["delivery_utc"]).tz_convert("UTC")] = o
lv = {}
for D in pd.date_range("2025-01-01", "2026-04-25", freq="D", tz="UTC"):
    prods = [D + pd.Timedelta(hours=h) for h in range(24)]
    if all(p in out_ for p in prods):
        x = _levels({"products": [p.isoformat() for p in prods], "outlook": [out_[p] for p in prods]}, None)
        if x: lv[D] = x
rows = []
for D, (L, S) in lv.items():
    r = [lv.get(D - pd.Timedelta(days=k)) for k in (7, 14)]
    if all(r):
        z = (L - (r[0][0] + r[1][0]) / 2) / LOAD_SCALE_MW - (S - (r[0][1] + r[1][1]) / 2) / SOLAR_SCALE_MW
        rows.append((str(D.date()), float(np.clip(z, -Z_CLIP, Z_CLIP))))
pd.DataFrame(rows, columns=["day", "z"]).to_csv("/tmp/r2v_R2V4/anom.csv", index=False); print(len(lv), "level days", len(rows), "z days")
