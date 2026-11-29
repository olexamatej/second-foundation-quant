"""Build panels from the krejzac mirror (GET-only data already on disk).
data/opp180_fieldfade/teams.parquet : day, team, pnl, implied_mw, style, is_us
data/opp180_fieldfade/hours.parquet : day, h, cap, y (spread), n (our net MWh), da, residual comp
"""
import json, glob
from pathlib import Path
import pandas as pd
ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data/opp180_fieldfade"; OUT.mkdir(parents=True, exist_ok=True)
T, H = [], []
for f in sorted(glob.glob(str(ROOT / "data/krejzac/days/*.json"))):
    d = json.load(open(f))
    if not d.get("complete"):
        print("partial, skipped", d["day"]); continue
    for t in d["teams"]:
        T.append(dict(day=d["day"], team=t["team_name"], pnl=t["pnl_eur"], imp=t.get("implied_avg_mw"),
                      style=t.get("inferred_style"), is_us=t["is_us"], cap=d["cap_mw"]))
    for h in d["hours"]:
        c = h.get("spread_components_eur_mwh") or {}
        H.append(dict(day=d["day"], h=h["hour_utc"], cap=d["cap_mw"], y=h["spread_eur_mwh"], n=h["our_net_mwh"],
                      da=h["day_ahead_price_eur_mwh"], res=c.get("residual")))
T, H = pd.DataFrame(T), pd.DataFrame(H)
T.to_parquet(OUT / "teams.parquet"); H.to_parquet(OUT / "hours.parquet")
print(len(T), len(H), T.day.min(), T.day.max(), T.team.nunique())
