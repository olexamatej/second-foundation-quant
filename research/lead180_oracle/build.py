"""Build hourly + team-day tables for r2 (60 MW) and r3 (180 MW) from the krejzac mirror and VM r3 analysis.

Outputs data/lead180_oracle/hourly.parquet and teamday.parquet. Read-only inputs, no network.
"""
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
KD = ROOT / "data/krejzac/days"
OUT = ROOT / "data/lead180_oracle"
R2_START, R3_START = "2025-07-31", "2026-11-23"


def main() -> None:
    hrows, trows = [], []
    for f in sorted(KD.glob("*.json")):
        d = json.loads(f.read_text())
        day = d["day"]
        if day < R2_START or not d.get("complete"):
            continue
        rnd = "r3" if day >= R3_START else "r2"
        for h in d["hours"]:
            if h.get("spread_eur_mwh") is None:
                continue
            comp = h.get("spread_components_eur_mwh") or {}
            hrows.append(dict(day=day, rnd=rnd, cap=d["cap_mw"], hour=h["hour_utc"], y=h["spread_eur_mwh"],
                              da=h["day_ahead_price_eur_mwh"], net=h.get("our_net_mwh"), pnl=h.get("our_pnl_eur"),
                              oracle=h.get("oracle_pnl_eur"), driver=h.get("dominant_driver"),
                              **{f"c_{k}": v for k, v in comp.items()}))
        for t in d["teams"]:
            trows.append(dict(day=day, rnd=rnd, cap=d["cap_mw"], team=t["team_name"], pnl=t["pnl_eur"],
                              mw=t.get("implied_avg_mw"), day_rank=t.get("day_rank"), is_us=t.get("is_us"),
                              style=t.get("inferred_style"),
                              full_buy=d["benchmarks"]["full_buy_eur"], ybar=d["benchmarks"]["mean_spread_eur_mwh"]))
    H = pd.DataFrame(hrows)
    T = pd.DataFrame(trows)
    # VM r3 analysis: fill status, side, forecasts, our net (cross-check)
    a = json.loads((OUT / "r3_analysis.json").read_text())["rows"]
    vm = []
    for r in a:
        fc = r["forecasts"]
        row = dict(day=r["delivery_utc"][:10], hour=r["hour_utc"], fill_status=r.get("fill_status"),
                   spread_side=r.get("spread_side"), vm_driver=r.get("dominant_driver"),
                   vm_net=(r.get("team") or {}).get("net_energy_mwh"), vm_pnl=(r.get("team") or {}).get("pnl_eur"),
                   oracle_net=(r.get("oracle") or {}).get("net_energy_mwh"),
                   vm_oracle=(r.get("oracle") or {}).get("pnl_eur"),
                   nowcast=(r.get("diagnostic_nowcast") or {}).get("spread_eur_mwh"))
        for k in ("wind", "solar", "load"):
            for i, v in enumerate(fc[k]["forecasters_mw"]):
                row[f"{k}_p{i}"] = v
            row[f"{k}_da"] = fc[k]["da_view_mw"]
            row[f"{k}_real"] = fc[k]["realised_mw"]
        row["th_ann"] = fc["thermal"].get("announced_mw")
        row["th_avail"] = fc["thermal"].get("available_mw")
        vm.append(row)
    V = pd.DataFrame(vm)
    H = H.merge(V, on=["day", "hour"], how="left")
    # our gate S_hat per hour from the live log
    sh = []
    for line in (ROOT / "runs/live/shat_final.jsonl").read_text().splitlines():
        r = json.loads(line)
        s = r["s_hat"]
        s = json.loads(s) if isinstance(s, str) else s
        for i, v in enumerate(s):
            sh.append(dict(day=r["day"], hour=i, shat=v, utc=r["utc"]))
    S = pd.DataFrame(sh).sort_values("utc").drop_duplicates(["day", "hour"], keep="last").drop(columns="utc")
    H = H.merge(S, on=["day", "hour"], how="left")
    H.to_parquet(OUT / "hourly.parquet")
    T.to_parquet(OUT / "teamday.parquet")
    print(H.shape, T.shape, H.groupby("rnd").day.nunique().to_dict(), "shat rows", H.shat.notna().sum())


if __name__ == "__main__":
    main()
