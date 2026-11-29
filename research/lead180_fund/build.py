"""Build the r3 (180 MW) daily table: gate-legal fundamentals, our S-hat, team PnL.

Inputs (cached, read-only):
  data/lead180_fund/r3_analysis.json   VM API rounds/r3/analysis
  data/krejzac/days/<day>.json         per-team day PnL
  runs/live/shat_final.jsonl           our gate S-hat per hour
Output: data/lead180_fund/r3_hourly.parquet, r3_daily.parquet
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data/lead180_fund"
TECHS = ("wind", "solar", "load")


def load_rows(files) -> list:
    rows = []
    for f in files:
        rows += json.load(open(f))["rows"]
    return rows


def hourly(rows) -> pd.DataFrame:
    recs = []
    for r in rows:
        m, fc = r["market"], r["forecasts"]
        rec = {
            "t": pd.Timestamp(r["delivery_utc"]),
            "hour": r["hour_utc"],
            "da": m["day_ahead_price_eur_mwh"],
            "spread": m["spread_eur_mwh"],
            "thermal_ann": fc["thermal"]["announced_mw"],
            "thermal_err": fc["thermal"]["error_mw"],
            "c_thermal_ex": fc["thermal"]["implied_spread_eur_mwh"],
            "nowcast": r["diagnostic_nowcast"]["spread_eur_mwh"],
            "team_pnl_h": r["team"]["pnl_eur"],
            "team_net_h": r["team"]["net_energy_mwh"],
        }
        for tech in TECHS:
            f = fc[tech]
            c = f["spread_per_mw_eur"]
            prov = np.array(f["forecasters_mw"], float)
            view = f["da_view_mw"]
            rec[f"{tech}_view"] = view
            rec[f"{tech}_real"] = f["realised_mw"]
            rec[f"{tech}_c"] = c
            rec[f"{tech}_sd"] = prov.std()
            for k in range(4):
                rec[f"{tech}_f{k+1}"] = prov[k]
                # spread implied if provider k were the truth (gate-legal)
                rec[f"{tech}_dev{k+1}"] = c * (prov[k] - view)
            rec[f"{tech}_deveq"] = c * (prov.mean() - view)
            rec[f"{tech}_devmed"] = c * (np.median(prov) - view)
            rec[f"{tech}_ex"] = f["implied_spread_eur_mwh"]  # ex-post component
        recs.append(rec)
    h = pd.DataFrame(recs)
    h["day"] = h["t"].dt.strftime("%Y-%m-%d")
    # our gate S-hat (last logged entry per delivery day)
    sh = {}
    for line in open(ROOT / "runs/live/shat_final.jsonl"):
        j = json.loads(line)
        sh[j["day"]] = j
    by_t = {}
    for j in sh.values():
        for p, s, dd in zip(j["products"], j["s_hat"], j["d_hat"]):
            by_t[pd.Timestamp(p)] = (s, dd)
    s_hat = [by_t.get(t, (np.nan, np.nan))[0] for t in h["t"]]
    d_hat = [by_t.get(t, (np.nan, np.nan))[1] for t in h["t"]]
    h["s_hat"] = s_hat
    h["d_hat"] = d_hat
    return h


def teams() -> pd.DataFrame:
    recs = []
    for f in sorted((ROOT / "data/krejzac/days").glob("*.json")):
        d = json.load(open(f))
        if not d.get("complete"):
            continue
        for t in d["teams"]:
            recs.append({"day": d["day"], "cap": d.get("cap_mw"), "team": t["team_name"],
                         "pnl": t["pnl_eur"], "imp": t.get("implied_avg_mw"),
                         "style": t.get("inferred_style")})
    return pd.DataFrame(recs)


def main():
    tm = teams()
    tm.to_parquet(OUT / "teams_daily.parquet")
    piv = tm.pivot_table(index="day", columns="team", values="pnl")
    for tag, files in (("r3", [OUT / "r3_analysis.json"]), ("r2", sorted(OUT.glob("r2_20*.json")))):
        build(tag, load_rows(files), piv)


def build(tag, rows, piv):
    h = hourly(rows)
    h.to_parquet(OUT / f"{tag}_hourly.parquet")
    feat = [c for c in h.columns if c not in ("t", "day", "hour")]
    d = h.groupby("day")[feat].mean()
    d["S"] = h.groupby("day")["spread"].sum()  # sum of hourly spreads (EUR/MWh*h)
    d["n"] = h.groupby("day")["spread"].count()
    d = d.join(piv.add_prefix("pnl:"), how="left")
    d.to_parquet(OUT / f"{tag}_daily.parquet")
    print(tag, h.shape, d.shape, d.index.min(), d.index.max(), "s_hat days", d.s_hat.notna().sum())


if __name__ == "__main__":
    main()
