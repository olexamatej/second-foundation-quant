"""Build hourly panel (r2 cache + fresh r3) with gate-legal features and team day PnL (krejzac).
Out: data/opp180_meow/hourly.parquet, teams.parquet"""
import json
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data/opp180_meow"
TECH = ("wind", "solar", "load")

def rows():
    fs = sorted((ROOT / "data/lead180_fund").glob("r2_20*.json")) + sorted(OUT.glob("r3_20*.json"))
    out = []
    for f in fs: out += json.load(open(f))["rows"]
    return out

def hourly():
    recs = []
    for r in rows():
        m, fc = r["market"], r["forecasts"]
        if m.get("spread_eur_mwh") is None: continue
        rec = dict(t=pd.Timestamp(r["delivery_utc"]), hour=r["hour_utc"], phase=r.get("phase"),
                   cap=r.get("capacity_phase_mw"), y=m["spread_eur_mwh"], da=m["day_ahead_price_eur_mwh"],
                   th_ann=fc["thermal"]["announced_mw"], q_us=(r.get("team") or {}).get("net_energy_mwh"),
                   nowcast=(r.get("diagnostic_nowcast") or {}).get("spread_eur_mwh"))
        for t in TECH:
            f = fc[t]; p = np.array(f["forecasters_mw"], float)
            rec[f"{t}_view"] = f["da_view_mw"]; rec[f"{t}_mean"] = p.mean(); rec[f"{t}_c"] = f["spread_per_mw_eur"]
            for k in range(4): rec[f"{t}_dev{k+1}"] = f["spread_per_mw_eur"] * (p[k] - f["da_view_mw"])
            rec[f"{t}_deveq"] = f["spread_per_mw_eur"] * (p.mean() - f["da_view_mw"])
            rec[f"{t}_ex"] = f["implied_spread_eur_mwh"]
        recs.append(rec)
    h = pd.DataFrame(recs).drop_duplicates("t", keep="last").sort_values("t").reset_index(drop=True)
    h["day"] = h.t.dt.strftime("%Y-%m-%d")
    return h

def teams():
    recs = []
    for f in sorted((ROOT / "data/krejzac/days").glob("*.json")):
        d = json.load(open(f))
        if not d.get("complete"): continue
        for t in d["teams"]:
            recs.append(dict(day=d["day"], cap=d.get("cap_mw"), team=t["team_name"], pnl=t["pnl_eur"],
                             imp=t.get("implied_avg_mw"), rank=t.get("day_rank"), style=t.get("inferred_style"),
                             regime=d.get("regime")))
    return pd.DataFrame(recs)

if __name__ == "__main__":
    h = hourly(); tm = teams()
    h.to_parquet(OUT / "hourly.parquet"); tm.to_parquet(OUT / "teams.parquet")
    print(h.shape, h.day.min(), h.day.max(), h.groupby("phase").day.nunique().to_dict())
    print(tm.shape, tm.day.min(), tm.day.max())
