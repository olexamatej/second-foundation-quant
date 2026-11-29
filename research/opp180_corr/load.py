"""Load krejzac day files: spreads S[day,24], our hourly net Q0[day,24], team PnL P[day,team], meta (cap, regime)."""
import json, os, numpy as np, pandas as pd
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
DAYS = ROOT / "data/krejzac/days"
US = "bahnaci.cz"

def load():
    S, Q0, P, meta = {}, {}, {}, []
    for f in sorted(DAYS.glob("*.json")):
        d = json.loads(f.read_text())
        if not d.get("complete") or len(d.get("hours") or []) != 24:
            continue
        hs = sorted(d["hours"], key=lambda h: h["hour_utc"])
        sp = [h["spread_eur_mwh"] for h in hs]
        if any(x is None for x in sp):
            continue
        day = d["day"]; S[day] = sp; Q0[day] = [h.get("our_net_mwh") or 0.0 for h in hs]
        P[day] = {t["team_name"]: t["pnl_eur"] for t in d["teams"]}
        meta.append(dict(day=day, cap=d.get("cap_mw"), regime=d.get("regime")))
    S = pd.DataFrame(S).T.sort_index(); S.columns = range(24)
    Q0 = pd.DataFrame(Q0).T.sort_index(); Q0.columns = range(24)
    P = pd.DataFrame(P).T.sort_index()
    return S, Q0, P, pd.DataFrame(meta).set_index("day")
