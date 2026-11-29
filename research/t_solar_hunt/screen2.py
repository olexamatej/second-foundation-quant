"""Ideas 4 (shape/shoulder), 5 (clear-sky envelope), 6 (cross-variable). Trailing stats use days <= D-2."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import pandas as pd
from screen import sol, d, report, wf_by_hour, rw_int, SP

pd.set_option("display.width", 200)
x = sol.copy()

# ---------- idea 4: shape ----------
print("== idea 4: shape / shoulder ==")
# predictability: walk-forward rw_int R^2-ish (corr) of se by hour
s3 = pd.read_parquet("sig_idea3.parquet")["rw_int_60"]
x["rw"] = s3.values
for hs, nm in [((8, 9), "shoulder AM 8-9"), ((10, 13), "level 10-13"), ((14, 15), "shoulder PM 14-15"), ((16, 17), "PM 16-17")]:
    y = x[x.h.between(*hs) & x.rw.notna() & x.s.notna()]
    print(f"{nm:18s} |se| {y.se.abs().mean():.2f} GW  IC(rw,se) {y.rw.corr(y.se):+.3f}  IC(rw,s) {y.rw.corr(y.s):+.3f}  "
          f"b_s/GW {np.polyfit(y.se.fillna(0), y.s, 1)[0]:+.1f}")
# shape signal: trailing realised shape relative to noon (h=11, 12 mean), median over D-15..D-2
x = x.sort_values(["di", "h"])
noon_a = x[x.h.isin([11, 12])].groupby("di").sa.mean()
noon_d = x[x.h.isin([11, 12])].groupby("di").sd.mean()
x["ra"] = x.sa / x.di.map(noon_a)
x["rd"] = x.sd / x.di.map(noon_d)
R = x.pivot(index="di", columns="h", values="ra")
Rh = R.shift(2).rolling(14, min_periods=7).median()  # days D-15..D-2
x["rhist"] = [Rh.at[a, b] if a in Rh.index else np.nan for a, b in zip(x.di, x.h)]
x["shape"] = (x.rhist - x.rd) * x.di.map(noon_d) / 1000  # GW: predicted error from shape only
x.loc[x.di.map(noon_d) < 500, "shape"] = np.nan
for hs in [(8, 9), (14, 17), (8, 17)]:
    report(f"shape {hs}", x.set_index(sol.index.name or x.index).shape if False else x["shape"].reindex(sol.index), hours=hs)

# ---------- idea 5: envelope ----------
print("== idea 5: clear-sky envelope ==")
A = x.pivot(index="di", columns="h", values="sa")
env = A.shift(2).rolling(30, min_periods=20).max()
x["env"] = [env.at[a, b] if a in env.index else np.nan for a, b in zip(x.di, x.h)]
x["r"] = x.sd / x.env
y = x[x.h.between(8, 15) & x.r.notna() & x.s.notna() & (x.env > 500)]
y["rb"] = pd.cut(y.r, [0, .3, .5, .7, .8, .9, 1.0, 1.1, 9])
print(y.groupby("rb", observed=True).agg(n=("se", "size"), se_mean=("se", "mean"), se_med=("se", "median"),
      se_skew=("se", lambda v: v.skew()), s_mean=("s", "mean"), sd=("sd", "mean")).round(2).to_string())
# walk-forward signal: expanding conditional mean of se by r-bin (lag 2 days)
bins = [0, .5, .7, .8, .9, 1.0, 1.1, 9]
x["rb"] = pd.cut(x.r, bins)
mid = x[x.h.between(8, 15) & x.env.gt(500)]
sig = pd.Series(np.nan, index=x.index)
for D in sorted(mid.di.unique()):
    tr = mid[(mid.di <= D - 2) & mid.se.notna()]
    if tr.di.nunique() < 60:
        continue
    cm = tr.groupby("rb", observed=True).se.mean() - tr.se.mean()  # bin effect net of overall bias
    te = mid[mid.di == D]
    sig.loc[te.index] = te.rb.map(cm).astype(float).values
x["envsig"] = sig
report("env binmean", x["envsig"].reindex(sol.index))
x["rlin"] = -(x.r - 0.8).clip(lower=0) * x.env / 1000  # fixed prior: forecast above 0.8 env -> overestimate
report("env prior", x["rlin"].reindex(sol.index))

# ---------- idea 6: cross-variable ----------
print("== idea 6: cross-variable (daily, hours 8-15) ==")
m = x[x.h.between(8, 15)]
dd = m.groupby("di").agg(se=("se", "mean"), s=("s", "mean"), day=("day", "first"))
dw = d[d.h.between(8, 15)].groupby("di").agg(we=("we", "mean"), lerr=("le", "mean"), wd=("wd", "mean"),
                                             wdisp=("wp0", "size"))
wpd = d[d.h.between(8, 15)].copy()
wpd["wdisp"] = wpd[[f"wp{i}" for i in range(4)]].std(axis=1)
wpd["sdisp"] = wpd[SP].std(axis=1)
dw["wdisp"] = wpd.groupby("di").wdisp.mean()
dw["sdisp"] = wpd.groupby("di").sdisp.mean()
dd = dd.join(dw)
dd["era"] = np.where(dd.day < "2026-11-23", "R2", "R3")
# midnight wind jump z (gate-legal: D 00 and D-1 23 both in the gate run)
wp = d.set_index(["di", "h"])[[f"wp{i}" for i in range(4)]].mean(axis=1)
j = {D: (wp.get((D, 0), np.nan) - wp.get((D - 1, 23), np.nan) - 300) / 2300 for D in dd.index}
dd["jz"] = pd.Series(j)
dd["wd_anom"] = (dd.wd - dd.wd.shift(2).rolling(30, min_periods=10).mean()) / 1000
for era, g in dd.groupby("era"):
    print(era, "same-day corr se~we %.2f se~le %.2f | gate-legal: se~jz %.2f se~wd_anom %.2f se~wdisp %.2f se~sdisp %.2f"
          " | s~jz %.2f" % (g.se.corr(g.we), g.se.corr(g.lerr), g.se.corr(g.jz), g.se.corr(g.wd_anom), g.se.corr(g.wdisp),
                            g.se.corr(g.sdisp), g.s.corr(g.jz)))
# by season
dd["mon"] = dd.day.str[5:7].astype(int)
dd["seas"] = np.where(dd.mon.between(4, 9), "sum", "win")
print(dd.groupby(["era", "seas"]).apply(lambda g: pd.Series({"se~we": g.se.corr(g.we), "se~le": g.se.corr(g.lerr),
      "se~wd_anom": g.se.corr(g.wd_anom), "s_resid~wd_anom": g.s.corr(g.wd_anom), "n": len(g)})).round(2).to_string())
x.drop(columns=["rb"]).to_parquet("x_ideas.parquet")
dd.to_parquet("dd_ideas.parquet")
