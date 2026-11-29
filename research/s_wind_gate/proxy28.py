"""2028 linear proxy (K 0.0195/0.03): inc = dq*s - K*dq*(q0+dq). Jan-Mar19 from trs_hourly q0; Apr20-May28 from r3live logged net.
Also diagnostic: do gate-known z / dv predict midday wind error and spread (all data)?"""
import sys, json
import numpy as np, pandas as pd
sys.path.insert(0, "."); import wg
h = pd.read_parquet("/tmp/sfk/trs_hourly.parquet")
h["t"] = pd.to_datetime(h.day) .dt.tz_localize("UTC") + pd.to_timedelta(h.h, "h")
w1 = pd.DataFrame({"t": h.t, "day": h.day, "h": h.h, "pm": h[["wf0","wf1","wf2","wf3"]].mean(1) / 1e3, "wv": h.wd / 1e3})
a = h[["day","h","s","q0"]].rename(columns={"q0": "q"}); a["src"] = "trs"
L = pd.read_csv("/tmp/sfk/cmp/r3live.csv"); w2 = wg.wind_frame("/tmp/sfk/cmp/r3live.csv")
b = pd.DataFrame({"day": w2.day, "h": w2.h, "s": L["market.spread_eur_mwh"], "q": L["team.net_energy_mwh"], "src": "live"})
S = wg.signals(pd.concat([w1, w2]))
print("example 2028-04-28:", S.loc["2028-04-28"].round(2).to_dict() if "2028-04-28" in S.index else "n/a")
x = pd.concat([a, b]).dropna(); x = x[x.day >= "2028-01-01"]
for lab, lo, hi in [("Jan-Mar19 28 (trs q0)", "2028-01-01", "2028-03-20"), ("Apr20-May28 28 (live net)", "2028-04-20", "2028-05-29")]:
    y = x[(x.day >= lo) & (x.day < hi)]
    for n in wg.NAMES:
        dq = np.array([np.clip(wg.target(q, hh, tuple(S.loc[d]) if d in S.index else None, 1.0)[n], -180, 180) - q for d, hh, q in zip(y.day, y.h, y.q)])
        for K in (0.0195, 0.03):
            inc = pd.Series(dq * y.s.values - K * dq * (y.q.values + dq)).groupby(y.day.values).sum()
            print(f"{lab:26s} {n} K{K} n{len(inc)} {inc.mean():+7.0f} t{inc.mean()/inc.std()*np.sqrt(len(inc)):+5.2f} ex5 {inc.sort_values().iloc[:-5].mean():+6.0f} active_days {(inc!=0).sum()}")
# diagnostic on R2/R3 hist (full csvs): midday mean spread & wind err vs signals
d = pd.concat([pd.read_csv(p, usecols=["delivery_utc","market.spread_eur_mwh","forecasts.wind.da_view_mw","forecasts.wind.realised_mw"]) for p in ["/tmp/sfk/full_r2.csv","/tmp/sfk/full_r3.csv"]])
t = pd.to_datetime(d.delivery_utc, utc=True); d = d[t.dt.hour.between(8, 15).values]; t = t[t.dt.hour.between(8, 15)]
g = pd.DataFrame({"s": d["market.spread_eur_mwh"].values, "we": (d["forecasts.wind.realised_mw"] - d["forecasts.wind.da_view_mw"]).values / 1e3}, index=t.dt.strftime("%Y-%m-%d").values).groupby(level=0).mean()
Sh = wg.signals(pd.concat([wg.wind_frame("/tmp/sfk/full_r2.csv"), wg.wind_frame("/tmp/sfk/full_r3.csv")])); g = g.join(Sh).dropna()
print("diag n", len(g), "corr(z, midday wind err)", g.z.corr(g.we).round(3), "corr(z, midday spread)", g.z.corr(g.s).round(3),
      "corr(dv, we)", g.dv.corr(g.we).round(3), "corr(dv, s)", g.dv.corr(g.s).round(3))
print("midday spread mean when z<-0.5:", g.s[g.z < -0.5].mean().round(2), "n", (g.z < -0.5).sum(), "| dv>0.5:", g.s[g.dv > 0.5].mean().round(2), "n", (g.dv > 0.5).sum(), "| all", g.s.mean().round(2))
