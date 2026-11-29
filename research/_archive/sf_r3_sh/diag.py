"""Post-H13 diagnosis: hit rate by |Ŝ| bucket / hour block, residual drivers, thermal & drift contribution."""
import glob, json
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]; O = Path(__file__).resolve().parent / "out"
d = pd.read_parquet(O / "variants.parquet"); d = d[d.spread.notna()].copy()
Lf = pd.read_parquet(ROOT / "data/live_forecasts/live_feat.parquet"); Lf.index = pd.to_datetime(Lf.index, utc=True)
rf, ol = {}, {}
for f in sorted(glob.glob("/tmp/sfrefit/rd_*.json")):
    r = json.load(open(f))
    for x in r["realised_fundamentals"]:
        if x.get("realised_available"): rf[pd.Timestamp(x["delivery_start"]).tz_convert("UTC")] = x
    for x in r["outlook"]: ol[pd.Timestamp(x["delivery_utc"]).tz_convert("UTC")] = x
RF = pd.DataFrame.from_dict(rf, orient="index"); OL = pd.DataFrame.from_dict(ol, orient="index")
d["wind_err"] = (RF.wind_mw.reindex(d.index) - Lf.wind_lvl.reindex(d.index)) / 1000
d["solar_err"] = (RF.solar_mw.reindex(d.index) - Lf.solar_lvl.reindex(d.index)) / 1000
d["load_err"] = (RF.demand_mw.reindex(d.index) - Lf.load_lvl.reindex(d.index)) / 1000
d["therm_err"] = (RF.thermal_available_mw.reindex(d.index) - OL.thermal_announced_mw.reindex(d.index)) / 1000
d["res_err"] = d.load_err - d.wind_err - d.solar_err
d["resid"] = d.spread - d.s_final
t = d.index
per = np.select([t >= "2026-01-26", t >= "2025-11-01", t >= "2025-08-01"], ["C post-H13 01-26+", "B Nov-01-25", "A Aug-Oct"], "0 pre-Aug")
d["per"] = per; d = d[d.per != "0 pre-Aug"]
d["hit"] = (np.sign(d.s_final) == np.sign(d.spread)).astype(float)
d["ab"] = pd.cut(d.s_final.abs(), [0, 5, 13, 25, 1e9], labels=["<5", "5-13", "13-25", "25+"])
d["hb"] = pd.cut(t[d.index.isin(d.index)].hour if False else d.index.hour, [-1, 5, 9, 16, 23], labels=["00-05", "06-09", "10-16", "17-23"])
q = lambda s: np.clip(s / 0.039, -60, 60)
d["pp"] = q(d.s_final) * d.spread
o = []
o.append("## hit rate sign(Ŝ_final) by |Ŝ| bucket (n h)\n" + d.pivot_table(index="ab", columns="per", values="hit", aggfunc=["mean", "count"], observed=True).round(3).to_string())
o.append("## hit rate by hour block\n" + d.pivot_table(index="hb", columns="per", values="hit", aggfunc="mean", observed=True).round(3).to_string())
o.append("## proxy pnl k€ by hour block\n" + (d.pivot_table(index="hb", columns="per", values="pp", aggfunc="sum", observed=True) / 1e3).round(0).to_string())
o.append("## corr(Ŝ_final, spread) / corr(Ŝ_v2r, spread) / mean spread / mean Ŝ / mean resid\n" + d.groupby("per").apply(lambda g: pd.Series({
    "corr_final": g.s_final.corr(g.spread), "corr_v2r": g.s_v2r.corr(g.spread), "corr_v2": g.s_v2.corr(g.spread),
    "mean_s": g.spread.mean(), "mean_shat": g.s_final.mean(), "mean_drift": g.drift.mean(), "mean_th": g.thermal.mean(),
    "resid_sd": g.resid.std(), "spread_sd": g.spread.std(), "days": g.day.nunique()})).round(3).to_string())
# drivers: per-period regression of resid on errors (GW)
X = ["wind_err", "solar_err", "load_err", "therm_err"]
rows = []
for p, g in d.dropna(subset=X).groupby("per"):
    A = np.column_stack([np.ones(len(g))] + [g[c] for c in X]); b = np.linalg.lstsq(A, g.resid, rcond=None)[0]
    fit = A @ b; r2 = 1 - ((g.resid - fit) ** 2).sum() / ((g.resid - g.resid.mean()) ** 2).sum()
    rows.append(dict(per=p, n=len(g), r2=r2, **{f"b_{c}": v for c, v in zip(["c"] + X, b)}, **{f"mean_{c}": g[c].mean() for c in X}, **{f"sd_{c}": g[c].std() for c in X}))
o.append("## resid = spread − Ŝ_final ~ errors (GW, realised − gate forecast)\n" + pd.DataFrame(rows).set_index("per").round(2).T.to_string())
# thermal / drift contribution (proxy pnl with vs without)
for k, s2 in (("no_thermal", d.s_final - d.thermal), ("no_drift", d.s_final - d.drift), ("v2r_only", d.s_v2r), ("no_lag1(v2+drift+th)", d.s_v2 + d.drift + d.thermal)):
    d["pp_" + k] = q(s2) * d.spread
o.append("## proxy k€: final vs component removed (Δ = final − without)\n" + (d.groupby("per")[["pp"] + [c for c in d.columns if c.startswith("pp_")]].sum() / 1e3).round(0).to_string())
th = d[d.thermal != 0]
o.append("## thermal overlay: hours≠0, mean adj, hit of sign(adj) vs resid-before-thermal\n" + th.groupby("per").apply(lambda g: pd.Series({
    "hours": len(g), "days": g.day.nunique(), "mean_adj": g.thermal.mean(), "mean_resid_pre": (g.spread - g.s_final + g.thermal).mean(),
    "sign_hit": (np.sign(g.thermal) == np.sign(g.spread - g.s_final + g.thermal)).mean(), "flips": (np.sign(g.s_final) != np.sign(g.s_final - g.thermal)).sum()})).round(3).to_string())
# daily post-H13
g = d[d.per.str.startswith("C")].groupby("day").agg(spread=("spread", "mean"), shat=("s_final", "mean"), drift=("drift", "first"), th=("thermal", "mean"),
    hit=("hit", "mean"), pp=("pp", "sum"), werr=("wind_err", "mean"), lerr=("load_err", "mean"), serr=("solar_err", "mean"), terr=("therm_err", "mean"))
g["pp"] /= 1e3
o.append("## post-H13 days (proxy k€)\n" + g.round(2).to_string())
txt = "\n\n".join(o); print(txt); (O / "diag.md").write_text(txt)
