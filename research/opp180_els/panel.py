"""Build day panel from krejzac day files + hourly from VM r3 CSVs. -> data/opp180_els/{teams.parquet,hours.parquet}"""
import glob, json
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]; OUT = ROOT / "data/opp180_els"
EQF = "Els Quantre Fantàstics"

def build():
    T, H = [], []
    for f in sorted(glob.glob(str(ROOT / "data/krejzac/days/*.json"))):
        d = json.load(open(f))
        if not d.get("complete"): continue
        day = d["day"]
        for t in d["teams"]:
            T.append(dict(day=day, team=t["team_name"], pnl=t["pnl_eur"], mw=t.get("implied_avg_mw"), style=t.get("inferred_style"),
                          rank=t.get("day_rank"), us=t.get("is_us"), cap=d.get("cap_mw"), regime=d.get("regime")))
        for h in d["hours"]:
            c = h.get("spread_components_eur_mwh") or {}
            H.append(dict(day=day, h=h["hour_utc"], s=h["spread_eur_mwh"], da=h["day_ahead_price_eur_mwh"], q_us_k=h.get("our_net_mwh"),
                          **{"c_" + k: v for k, v in c.items()}, driver=h.get("dominant_driver")))
    T, H = pd.DataFrame(T), pd.DataFrame(H)
    T.to_parquet(OUT / "teams.parquet"); H.to_parquet(OUT / "khours.parquet")
    fs = sorted(glob.glob(str(OUT / "r3_*.csv")))
    v = pd.concat([pd.read_csv(f, low_memory=False) for f in fs], ignore_index=True)
    v["t"] = pd.to_datetime(v.delivery_utc, utc=True); v = v.drop_duplicates("t", keep="last").sort_values("t")
    v["day"], v["h"] = v.t.dt.strftime("%Y-%m-%d"), v.t.dt.hour
    v.to_parquet(OUT / "vm_r3.parquet")
    return T, H, v

if __name__ == "__main__":
    T, H, v = build()
    print(T.groupby("cap").day.agg(["min", "max", "nunique"]))
    e = T[T.team == EQF]; print("EQF days", len(e), e.day.min(), e.day.max())
    print("VM", v.day.min(), v.day.max(), v["market.spread_eur_mwh"].notna().sum())
