"""Check 1: component break. Stage outputs and increments vs spread, by period; rolling 30d day-level corr / slope."""
import numpy as np, pandas as pd, sys
d = pd.read_parquet("../../data/shat_full.parquet").dropna(subset=["spread"])
d["day"] = pd.to_datetime(d.day)
d["v2"] = d.s_v2; d["v2r"] = d.s_v2r; d["v2r_drift"] = d.s_v2r + d.drift; d["final"] = d.s_final
d["inc_lag1"] = d.s_v2r - d.s_v2; d["inc_drift"] = d.drift; d["inc_thermal"] = d.thermal
P = [("Jan-Mar", "2025-01-01", "2025-03-31"), ("Apr-Jun", "2025-04-01", "2025-06-30"), ("Jul1-30", "2025-07-01", "2025-07-30"),
     ("60a Jul31-Oct", "2025-07-31", "2025-10-31"), ("60b Nov-Jan25", "2025-11-01", "2026-01-25"), ("H13 Jan26-", "2026-01-26", "2026-03-01")]
def st(x, y):
    x, y = np.asarray(x), np.asarray(y); m = np.isfinite(x) & np.isfinite(y); x, y = x[m], y[m]
    if x.std() == 0: return dict(n=len(x))
    b = np.cov(x, y)[0, 1] / x.var(); c = np.corrcoef(x, y)[0, 1]
    nz = x != 0; hit = (np.sign(x[nz]) == np.sign(y[nz])).mean()
    e = np.sign(x) * y; a = np.abs(x)
    return dict(n=len(x), slope=round(b, 2), corr=round(c, 3), hit=round(hit, 3),
                e0_10=round(e[a < 10].mean(), 1), e10_25=round(e[(a >= 10) & (a < 25)].mean(), 1), e25=round(e[a >= 25].mean(), 1))
out = []
for col in ["v2", "v2r", "v2r_drift", "final", "inc_lag1", "inc_drift", "inc_thermal"]:
    for nm, a, b in P:
        s = d[(d.day >= a) & (d.day <= b)]
        r = st(s[col], s.spread); r.update(col=col, per=nm)
        # day-level
        g = s.groupby("day")[[col, "spread"]].mean()
        r["dcorr"] = round(np.corrcoef(g[col], g.spread)[0, 1], 3) if g[col].std() > 0 else np.nan
        # within-day (demeaned)
        x = s[col] - s.groupby("day")[col].transform("mean"); y = s.spread - s.groupby("day").spread.transform("mean")
        r["wcorr"] = round(np.corrcoef(x, y)[0, 1], 3) if x.std() > 0 else np.nan
        # increment conditional: does adding it help? corr of increment with residual of prior stage
        out.append(r)
o = pd.DataFrame(out)[["col", "per", "n", "slope", "corr", "dcorr", "wcorr", "hit", "e0_10", "e10_25", "e25"]]
print(o.to_string(index=False))
# increment against residual of previous stage
print("\nincrement vs residual of previous stage (corr, slope)")
for inc, prev in [("inc_lag1", "v2"), ("inc_drift", "v2r"), ("inc_thermal", "v2r_drift")]:
    for nm, a, b in P:
        s = d[(d.day >= a) & (d.day <= b)]; res = s.spread - s[prev]; x = s[inc]
        if x.std() > 0: print(inc, nm, round(np.corrcoef(x, res)[0, 1], 3), round(np.cov(x, s.spread)[0, 1] / x.var(), 2))
# rolling 30-day windows: hourly corr, day corr, within corr, slope for final and v2
print("\nrolling 30d (step 10d), final & v2")
days = sorted(d.day.unique())
rows = []
for i in range(0, len(days) - 30, 7):
    w = d[(d.day >= days[i]) & (d.day < days[i] + pd.Timedelta(days=30))]
    g = w.groupby("day")[["final", "v2", "spread"]].mean()
    x = w.final - w.groupby("day").final.transform("mean"); y = w.spread - w.groupby("day").spread.transform("mean")
    rows.append(dict(start=str(days[i].date()), corr_f=round(np.corrcoef(w.final, w.spread)[0, 1], 2), slope_f=round(np.cov(w.final, w.spread)[0, 1] / w.final.var(), 2),
                     corr_v2=round(np.corrcoef(w.v2, w.spread)[0, 1], 2), dcorr_f=round(np.corrcoef(g.final, g.spread)[0, 1], 2), wcorr_f=round(np.corrcoef(x, y)[0, 1], 2),
                     sd_sp=round(w.spread.std(), 1), sd_f=round(w.final.std(), 1), mean_sp=round(w.spread.mean(), 1)))
print(pd.DataFrame(rows).to_string(index=False))
# CUSUM of daily edge sign(final)*spread*min(|f|/25,1) demeaned on pre period
d["pnl"] = np.sign(d.final) * np.minimum(np.abs(d.final) / 25, 1) * d.spread
dp = d.groupby("day").pnl.sum()
pre = dp[dp.index < "2025-07-01"].mean()
cs = (dp - pre).cumsum()
print("\nCUSUM (pnl proxy minus Jan-Jun mean", round(pre, 1), ") at dates:")
for t in ["2025-05-01", "2025-06-01", "2025-06-15", "2025-07-01", "2025-07-10", "2025-07-20", "2025-07-31", "2025-08-15", "2025-09-01", "2025-10-01", "2025-11-01", "2025-12-01", "2026-01-01", "2026-02-15"]:
    print(t, round(cs[cs.index <= t].iloc[-1], 0))
# best single breakpoint (max of two-mean split) on daily pnl, Apr..Dec
s = dp[(dp.index >= "2025-03-01") & (dp.index <= "2025-12-31")]
best = max(((abs(s[:k].mean() - s[k:].mean()) * np.sqrt(k * (len(s) - k) / len(s)) / s.std(), s.index[k]) for k in range(20, len(s) - 20)))
print("best breakpoint (daily proxy pnl):", best)
for col in ["final", "v2"]:
    g = d.groupby("day").apply(lambda z: np.corrcoef(z[col], z.spread)[0, 1])
    s = g[(g.index >= "2025-03-01") & (g.index <= "2025-12-31")].dropna()
    best = max(((abs(s[:k].mean() - s[k:].mean()) * np.sqrt(k * (len(s) - k) / len(s)) / s.std(), s.index[k]) for k in range(20, len(s) - 20)))
    print("best breakpoint within-day corr", col, best)
