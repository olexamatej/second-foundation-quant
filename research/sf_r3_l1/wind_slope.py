"""Why does resid react more to wind forecast error? Slope of resid (spread − Ŝ_final) and of spread on werr (GW) by
month, with DA level, thermal margin and the local DA supply-curve slope (€/MWh per GW) from the released curves."""
import glob, json
from pathlib import Path
import numpy as np, pandas as pd
O = Path(__file__).resolve().parent / "out"
d = pd.read_parquet(O / "live_arms.parquet")
da, marg = {}, {}
for f in sorted(glob.glob("/tmp/sfrefit/rd_*.json")):
    r = json.load(open(f))
    for m in r["market"]:
        if m.get("day_ahead_price_eur_mwh") is not None: da[pd.Timestamp(m["delivery_start"]).tz_convert("UTC")] = m["day_ahead_price_eur_mwh"]
    for x in r["realised_fundamentals"]:
        if x.get("realised_available"):
            marg[pd.Timestamp(x["delivery_start"]).tz_convert("UTC")] = (x.get("thermal_available_mw") or np.nan) - ((x.get("demand_mw") or 0) - (x.get("wind_mw") or 0) - (x.get("solar_mw") or 0))
d["da"] = pd.Series(da).reindex(d.index); d["margin"] = pd.Series(marg).reindex(d.index) / 1000
slope = {}
for f in sorted(glob.glob("/home/dev/projects/personal/second-foundation-quant/data/orders_decode/curves/curves_202*.json") + glob.glob("/tmp/tl/curves/curves_202*.json")):
    c = json.load(open(f))
    for pr in c["products"]:
        p = np.asarray(pr["price_eur_mwh"], float); S = np.asarray(pr["cumulative_supply_mw"], float); D = np.asarray(pr["cumulative_demand_mw"], float)
        i = np.argmin(np.abs(S - D)); lo, hi = max(i - 3, 0), min(i + 3, len(p) - 1)
        if S[hi] - S[lo] > 0: slope[pd.Timestamp(pr["delivery_start"]).tz_convert("UTC")] = (p[hi] - p[lo]) / (S[hi] - S[lo]) * 1000
d["curve_slope"] = pd.Series(slope).reindex(d.index)
g = d.dropna(subset=["werr", "spread"]); g = g[g.index >= "2025-03-01"]
rows = []
for m, x in g.groupby(g.index.to_period("M")):
    b_res = np.polyfit(x.werr, x.resid, 1)[0]; b_sp = np.polyfit(x.werr, x.spread, 1)[0]
    rows.append(dict(month=str(m), n=len(x), b_resid=b_res, b_spread=b_sp, sd_werr=x.werr.std(), da=x.da.mean(), margin_gw=x.margin.mean(),
                     curve_slope=x.curve_slope.median(), corr_wa_werr=x.wa.corr(x.werr)))
T = pd.DataFrame(rows).set_index("month").round(2)
cc = T[["b_resid", "da", "margin_gw", "curve_slope"]].corr().b_resid.round(2)
# within-hour: slope interacted with margin terciles (all live)
g["mt"] = pd.qcut(g.margin, 3, labels=["tight", "mid", "loose"])
I = g.groupby("mt", observed=True).apply(lambda x: pd.Series({"n": len(x), "b_resid": np.polyfit(x.werr, x.resid, 1)[0], "da": x.da.mean()})).round(2)
txt = "## monthly slope of resid / spread on wind error (GW)\n" + T.to_string() + "\n\ncorr across months with b_resid:\n" + cc.to_string() + "\n\n## by realised thermal margin tercile\n" + I.to_string()
(O / "wind_slope.md").write_text(txt); print(txt)
