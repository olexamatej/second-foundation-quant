"""Shared loader: live daily team PnL (published) + live hourly spreads and our hourly net energy.

Data: research/rival_proxy/data/ (GET-only Strategy Lab dashboard, see fetch.sh). Not in git.
"""
from __future__ import annotations

import glob
import json
from pathlib import Path

import numpy as np
import pandas as pd

D = Path(__file__).resolve().parent / "data"
RIVALS = ["Els Quantre Fantàstics", "Mixstars", "Pastikari", "aLLMighty aLLMonds", "gex"]
SHORT = {"Els Quantre Fantàstics": "Els", "Mixstars": "Mixstars", "Pastikari": "Pastikari",
         "aLLMighty aLLMonds": "aLLMonds", "gex": "gex", "bahnaci.cz": "my"}


def teams() -> pd.DataFrame:
    T = json.load(open(D / "teams_all.json"))
    names = {t["team_id"]: t["team_name"] for t in T["teams"]}
    rows = [(d["day"], tid, v) for d in T["daily"] for tid, v in (d.get("published_pnl_eur") or {}).items()]
    P = pd.DataFrame(rows, columns=["day", "tid", "pnl"]).pivot(index="day", columns="tid", values="pnl")
    P = P.rename(columns=names)
    cap = {d["day"]: d.get("cap_mw") for d in T["daily"]}
    done = {d["day"]: d.get("settled_hours") for d in T["daily"]}
    P["cap_mw"] = pd.Series(cap)
    P["settled"] = pd.Series(done)
    return P


def hours() -> pd.DataFrame:
    H = []
    for f in sorted(glob.glob(str(D / "range_*.json"))):
        for day in json.load(open(f))["days"]:
            for r in day["rows"]:
                tr = r.get("team_result") or {}
                H.append(dict(t=r["delivery_utc"], day=day["day"], s=r["spread_eur_mwh"],
                              us_mwh=tr.get("net_energy_mwh"), us_pnl=tr.get("pnl_eur")))
    H = pd.DataFrame(H).dropna(subset=["s"]).drop_duplicates("t")
    H["t"] = pd.to_datetime(H["t"], utc=True)
    H["h"] = H.t.dt.hour
    return H.sort_values("t").reset_index(drop=True)


def spread_matrix(H: pd.DataFrame) -> pd.DataFrame:
    """day x hour spread matrix (complete days only)."""
    M = H.pivot(index="day", columns="h", values="s")
    return M[M.notna().sum(axis=1) == 24]
