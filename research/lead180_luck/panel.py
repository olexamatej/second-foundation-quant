"""Build team x day PnL panel + hourly market panel from the krejzac mirror (read-only)."""
import glob, json, pathlib
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = ROOT / "data" / "lead180_luck"
OUT.mkdir(parents=True, exist_ok=True)

rows, hrs, days = [], [], []
for f in sorted(glob.glob(str(ROOT / "data/krejzac/days/*.json"))):
    d = json.load(open(f))
    if not d.get("complete"):
        continue
    day, cap = d["day"], d["cap_mw"]
    b = d["benchmarks"]
    days.append(dict(day=day, cap=cap, regime=d.get("regime"), full_buy=b["full_buy_eur"],
                     oracle=b["oracle_eur"], mean_spread=b["mean_spread_eur_mwh"]))
    cl = {}
    for i, c in enumerate(d.get("clusters") or []):
        for m in c.get("members", c.get("team_names", [])) if isinstance(c, dict) else []:
            cl[m if isinstance(m, str) else m.get("team_name")] = i
    for t in d["teams"]:
        rows.append(dict(day=day, cap=cap, team=t["team_name"], pnl=t["pnl_eur"], day_rank=t.get("day_rank"),
                         style=t.get("inferred_style"), mw=t.get("implied_avg_mw"),
                         cluster_size=t.get("cluster_size"), is_us=t.get("is_us")))
    for h in d["hours"]:
        comp = h.get("spread_components_eur_mwh") or {}
        hrs.append(dict(day=day, cap=cap, hour=h["hour_utc"], da=h["day_ahead_price_eur_mwh"],
                        spread=h["spread_eur_mwh"], driver=h.get("dominant_driver"),
                        our_net=h.get("our_net_mwh"), our_pnl=h.get("our_pnl_eur"),
                        **{"c_" + k: v for k, v in comp.items()}))
pd.DataFrame(rows).to_csv(OUT / "team_day.csv", index=False)
pd.DataFrame(hrs).to_csv(OUT / "hours.csv", index=False)
pd.DataFrame(days).to_csv(OUT / "days.csv", index=False)
print(len(rows), len(hrs), len(days))
