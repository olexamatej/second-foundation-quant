"""Decode team-hour positions for 2025-05-16..10-15 (curves + per-team daily PnL + hourly spreads).

Uses research/orders_decode/decode.py (extract_day, attribute_day). For days without a
data/orders_decode/teams file, it builds the team PnL list from /tmp/sfm/teams.json and the
hourly spread from /tmp/sfm/r_*.json. Writes research/sf_re_re4/out/q.parquet (team, day, cap, h, q).
Read-only on data/; nothing is sent to the game.
"""
from __future__ import annotations

import glob
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "research/orders_decode"))
import decode as D  # noqa: E402
from fetch import curves_path  # noqa: E402

OUT = Path(__file__).resolve().parent / "out"


def spreads():
    S = {}
    for f in sorted(glob.glob("/tmp/sfm/r_*.json")):
        for d in json.load(open(f))["days"]:
            rows = sorted(d["rows"], key=lambda r: r["delivery_utc"])
            if len(rows) == 24 and all(r["spread_eur_mwh"] is not None for r in rows):
                S[d["day"]] = [float(r["spread_eur_mwh"]) for r in rows]
    return S


def team_days():
    j = json.load(open("/tmp/sfm/teams.json"))
    names = {t["team_id"]: (t["team_name"], t["is_us"]) for t in j["teams"]}
    T = {}
    for d in j["daily"]:
        p = d["published_pnl_eur"]
        if isinstance(p, str):
            import ast
            p = ast.literal_eval(p)
        T[d["day"]] = (d["cap_mw"], [dict(team_name=names[k][0], is_us=names[k][1], pnl_eur=v) for k, v in p.items() if k in names])
    return T


S = spreads()
TD = team_days()


def one(day):
    cp = curves_path(day)
    if not cp or day not in S or day not in TD:
        return []
    cap, teams = TD[day]
    products = json.loads(cp.read_text())["products"]
    try:
        orders, _ = D.extract_day(products, float(cap))
        spread = np.array(S[day])
        att = D.attribute_day([t["pnl_eur"] for t in teams], orders, float(cap), spread)
    except Exception as e:  # noqa: BLE001
        print(day, "ERR", e, file=sys.stderr)
        return []
    rows = []
    for t, (tier, sols) in zip(teams, att):
        if len(sols) == 1 and sols[0] is not None:
            for h, q in enumerate(sols[0]):
                rows.append(dict(team=t["team_name"], day=day, cap=cap, h=h, q=q, status=tier))
    return rows


if __name__ == "__main__":
    days = [d for d in sorted(TD) if "2025-05-16" <= d <= "2025-10-15"]
    with ProcessPoolExecutor(10) as ex:
        R = [r for rs in ex.map(one, days) for r in rs]
    OUT.mkdir(exist_ok=True)
    df = pd.DataFrame(R)
    df.to_parquet(OUT / "q.parquet")
    print(df.groupby(["team", "cap"]).day.nunique().unstack().fillna(0).astype(int).sort_values(60.0, ascending=False).head(25))
