"""GET-only: VM rounds/r3/analysis by month -> data/opp180_corr/fc_r3.parquet (gate forecasts per hour).
  .venv/bin/python -I research/opp180_corr/fetch_fc.py"""
import json, urllib.request, calendar
from pathlib import Path
import pandas as pd
ROOT = Path(__file__).resolve().parents[2]; OUT = ROOT / "data/opp180_corr"; OUT.mkdir(parents=True, exist_ok=True)
U = "http://10.77.42.1/dashboard/api/agent/v1/rounds/r3/analysis?start={}&end={}"
rows = []
for y, m in [(2026, 11), (2026, 12)] + [(2027, i) for i in range(1, 7)]:
    a = f"{y}-{m:02d}-{23 if (y, m) == (2026, 11) else 1:02d}"; b = f"{y}-{m:02d}-{calendar.monthrange(y, m)[1]:02d}"
    d = json.loads(urllib.request.urlopen(U.format(a, b), timeout=300).read())
    for r in d["rows"]:
        f = r["forecasts"]; mk = r["market"]
        rec = {"ts": r["delivery_utc"], "spread": mk.get("spread_eur_mwh"), "da": mk.get("day_ahead_price_eur_mwh")}
        for k in ("wind", "solar", "load"):
            fc = f[k]["forecasters_mw"]; rec[k + "_da"] = f[k]["da_view_mw"]; rec[k + "_mean"] = sum(fc) / len(fc)
            rec[k + "_real"] = f[k].get("realised_mw")
        rec["team_net"] = (r.get("team") or {}).get("net_energy_mwh")
        rows.append(rec)
    print(a, b, len(d["rows"]))
df = pd.DataFrame(rows); df["ts"] = pd.to_datetime(df["ts"]); df["day"] = df.ts.dt.strftime("%Y-%m-%d"); df["h"] = df.ts.dt.hour
df.to_parquet(OUT / "fc_r3.parquet"); print(df.day.min(), df.day.max(), len(df), df.spread.notna().sum())
