"""Side stats restricted to one-sided days (dashboard implied_avg_mw is only defined there). Reads out_days.csv."""
from pathlib import Path
import numpy as np, pandas as pd
w = pd.read_csv(Path(__file__).resolve().parent / "out_days.csv", index_col=0)
o = w[w.regime != "mixed"].copy(); print("one-sided days", len(o))
s = np.sign
for k in ["gex", "allm", "qs595"]:
    m = o[k + "_mw"].notna()
    print(k, "same side as us", round(np.mean(s(o.loc[m, k+"_mw"]) == s(o.loc[m, "us_mw"])), 2),
          "right side", round(np.mean(s(o.loc[m, k+"_mw"]) == s(o.loc[m, "fb"])), 2), "|mw|", round(o.loc[m, k+"_mw"].abs().mean(), 1))
print("us right side", round(np.mean(s(o.us_mw) == s(o.fb)), 2), "|mw|", round(o.us_mw.abs().mean(), 1))
o["ls"] = s(o[["gex_mw", "allm_mw", "qs595_mw"]].sum(axis=1))
d = o[o.ls != s(o.us_mw)]
print("one-sided disagree days", len(d), "gap", round(d.gap.sum()), "lead right", round(np.mean(d.ls == s(d.fb)), 2))
for f in ["am1", "d2", "pm2", "ew7"]:
    print(f, "pred lead side on disagree", round(np.mean(s(d[f]) == d.ls), 2),
          " pred realised side one-sided", round(np.mean(s(o[f]) == s(o.fb)), 2), " all 54d", round(np.mean(s(w[f]) == s(w.fb)), 2))
pd.set_option("display.width", 250)
print(d[["regime", "fb", "us", "us_mw", "gex_mw", "allm_mw", "qs595_mw", "am1", "d2", "ew7", "gap"]].round(0).to_string())
mx = w[w.regime == "mixed"]
print("mixed days", len(mx), mx[["us", "gex", "allm", "qs595", "fb", "hb"]].sum().round(-3).to_dict())
print("one-sided sums", o[["us", "gex", "allm", "qs595", "fb", "hb"]].sum().round(-3).to_dict())
