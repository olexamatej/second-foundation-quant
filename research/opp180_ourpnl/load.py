import json
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]

def hourly():
    rows = []
    for f in sorted((HERE / "cache").glob("r3_*.json")):
        for r in json.loads(f.read_text()):
            m, fc, t = r.get("market") or {}, r.get("forecasts") or {}, r.get("team") or {}
            w = (fc.get("wind") or {}).get("forecasters_mw") or [np.nan] * 4
            rows.append(dict(t=pd.Timestamp(r["delivery_utc"]), h=r["hour_utc"], strategy=r.get("strategy"),
                             settled=bool(r.get("realised_available")), y=m.get("spread_eur_mwh"),
                             da=m.get("day_ahead_price_eur_mwh"),
                             pnl=t.get("pnl_eur"), q=t.get("net_energy_mwh"), driver=r.get("dominant_driver"),
                             w1=w[0], w2=w[1], w3=w[2], w4=w[3],
                             wind_err=(fc.get("wind") or {}).get("error_mw"),
                             solar_err=(fc.get("solar") or {}).get("error_mw"),
                             solar_da=(fc.get("solar") or {}).get("da_view_mw"),
                             wind_da=(fc.get("wind") or {}).get("da_view_mw")))
    d = pd.DataFrame(rows).drop_duplicates("t").sort_values("t").reset_index(drop=True)
    d["day"] = d.t.dt.tz_convert("UTC").dt.floor("D").dt.tz_localize(None)
    return d

def krejzac_days(start, end):
    out = {}
    for f in sorted((ROOT / "data/krejzac/days").glob("*.json")):
        if not (start <= f.stem <= end): continue
        out[f.stem] = json.loads(f.read_text())
    return out
