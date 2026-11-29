"""Loader: published daily team PnL + daily benchmarks (teams?days=all) and live hourly spreads (market/range).
Data in research/leaders60/data/ (GET-only https://sf.krejzac.cz, see fetch_failover.sh). Not in git."""
from __future__ import annotations
import glob, json
from pathlib import Path
import pandas as pd

D = Path(__file__).resolve().parent / "data"
US = "bahnaci.cz"

def teams() -> tuple[pd.DataFrame, pd.DataFrame]:
    """(P: day x team PnL, B: day x benchmark columns); complete 24h days only."""
    T = json.load(open(D / "teams.json"))
    names = {t["team_id"]: t["team_name"] for t in T["teams"]}
    days = [x for x in T["daily"] if x["settled_hours"] == 24]
    P = pd.DataFrame({x["day"]: x["published_pnl_eur"] for x in days}).T.rename(columns=names).sort_index()
    cols = ["cap_mw", "full_buy_eur", "full_sell_eur", "hourly_bias_eur", "oracle_eur", "regime", "dominant_driver",
            "our_fill_pct", "wrong_side_cost_eur", "underfill_cost_eur", "our_net_mwh", "best_cluster_size", "best_match"]
    B = pd.DataFrame([{k: x.get(k) for k in cols} | {"day": x["day"]} for x in days]).set_index("day").sort_index()
    return P, B

def hours() -> pd.DataFrame:
    H = []
    for f in sorted(glob.glob(str(D / "range_*.json"))):
        for day in json.load(open(f))["days"]:
            for r in day["rows"]:
                tr = r.get("team_result") or {}
                H.append(dict(t=r["delivery_utc"], s=r["spread_eur_mwh"], da=r["day_ahead_price_eur_mwh"],
                              vol=r["day_ahead_volume_mw"], us_mwh=tr.get("net_energy_mwh")))
    H = pd.DataFrame(H).dropna(subset=["s"]).drop_duplicates("t")
    H["t"] = pd.to_datetime(H["t"], utc=True)
    H["day"] = H.t.dt.strftime("%Y-%m-%d"); H["h"] = H.t.dt.hour
    return H.sort_values("t").reset_index(drop=True)
