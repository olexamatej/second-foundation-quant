"""impact180: hourly live table (ours + fundamentals residual) and daily crowd counts from the failover dashboard.

Read-only. Inputs (fetched by fetch.sh into $IMPACT180_CACHE): teams_all.json (api/agent/v1/teams?days=all) and
ana/<day>.json (api/market/analysis?day=...). Output: out/hours.csv, out/days.csv.
Run: IMPACT180_CACHE=<dir> .venv/bin/python -I research/impact180/build.py
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import numpy as np
import pandas as pd

C = Path(os.environ["IMPACT180_CACHE"])
OUT = Path(__file__).resolve().parent / "out"
OUT.mkdir(exist_ok=True)
T = json.load(open(C / "teams_all.json"))
US = T["our_team"]["team_id"]


def full_match(p: float, bench: float) -> bool:
    """A team 'went full' on a side if its published PnL equals that side's frictionless benchmark (±1 %)."""
    return abs(bench) > 50 and abs(p - bench) <= 0.01 * abs(bench) + 1.0


D = []
for d in T["daily"]:
    if d.get("settled_hours") != 24:
        continue
    pub = {k: v for k, v in d["published_pnl_eur"].items() if v is not None}
    fb, fs = d["full_buy_eur"], d["full_sell_eur"]
    nb = sum(full_match(v, fb) for k, v in pub.items() if k != US)
    ns = sum(full_match(v, fs) for k, v in pub.items() if k != US)
    D.append(dict(day=d["day"], cap=d["cap_mw"], n_teams=len(pub), n_fullbuy=nb, n_fullsell=ns,
                  full_buy_eur=fb, our_pnl=d["our_pnl_eur"], our_net_mwh=d["our_net_mwh"],
                  us_fullbuy=full_match(pub.get(US, np.nan), fb), us_fullsell=full_match(pub.get(US, np.nan), fs)))
days = pd.DataFrame(D)

H = []
for f in sorted((C / "ana").glob("*.json")):
    a = json.load(open(f))
    cap = (a.get("order_constraints") or {}).get("max_buy_mw_per_product")
    for r in a["rows"]:
        if not r.get("realised_available"):
            continue
        c = r.get("spread_components_eur_mwh") or {}
        t = pd.Timestamp(r["delivery_utc"])
        H.append(dict(day=a["day"], hour=t.hour, cap=cap, spread=r["spread_eur_mwh"], da=r["day_ahead_price_eur_mwh"],
                      realised=r["realised_price_eur_mwh"], our_net=r.get("net_energy_mwh"), pnl=r.get("pnl_eur"),
                      **{f"c_{k}": v for k, v in c.items()}))
hours = pd.DataFrame(H)
hours.to_csv(OUT / "hours.csv", index=False)
days.to_csv(OUT / "days.csv", index=False)
print(len(hours), len(days), hours.our_net.notna().mean(), hours.c_residual.notna().mean())
print(days.groupby("cap")[["n_fullbuy", "n_fullsell"]].describe().T)
