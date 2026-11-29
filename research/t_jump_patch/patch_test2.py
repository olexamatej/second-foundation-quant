"""Follow-up: rolling percentile of persistence beta; jump decomposition (new-run bias vs old-run correction)."""
import numpy as np, pandas as pd
g = pd.read_csv("/home/dev/projects/personal/second-foundation-quant/research/t_jump_patch/daily.csv", index_col=0, parse_dates=True)
N = 16; hist = g.index < "2028-02-15"
# pooled persistence beta across providers per day-window
J = np.stack([g[f"j{i}"] for i in range(1, 5)], 1); E = np.stack([g[f"e{i}"] for i in range(1, 5)], 1)
B0 = np.stack([g[f"b0_{i}"] for i in range(1, 5)], 1); B23 = np.stack([g[f"b23_{i}"] for i in range(1, 5)], 1)
# provider-specific (demeaned across providers) => removes common realised shock
Jd = J - J.mean(1, keepdims=True); Ed = E - E.mean(1, keepdims=True)
def wbeta(a, b, idx):
    x, y = a[idx].ravel(), b[idx].ravel(); m = ~(np.isnan(x) | np.isnan(y)); x, y = x[m], y[m]
    return np.polyfit(x, y, 1)[0], np.corrcoef(x, y)[0, 1]
n = len(g)
rows = []
for k in range(N, n + 1):
    idx = slice(k - N, k)
    b, c = wbeta(J, E, idx); bd, cd = wbeta(Jd, Ed, idx)
    # jump decomposition: corr(j, b0) (new-run bias) vs corr(j, -b23) (old-run correction)
    _, cb0 = wbeta(J, B0, idx); _, cb23 = wbeta(J, -B23, idx)
    rows.append((g.index[k - 1], b, c, bd, cd, cb0, cb23))
R = pd.DataFrame(rows, columns=["end", "beta", "corr", "beta_dm", "corr_dm", "c_j_b0", "c_j_negb23"]).set_index("end")
now = R.iloc[-1]; H = R[R.index < "2028-02-15"]
print(f"16d window ending {R.index[-1].date()} vs {len(H)} historical windows (R2+R3)")
for c in R:
    print(f"{c:11s} now {now[c]:+.3f}  hist median {H[c].median():+.3f}  pct {(H[c] < now[c]).mean()*100:5.1f}%  min {H[c].min():+.3f}")
print("\nlowest historical beta windows (end dates):")
print(H.beta.nsmallest(8).round(3).to_string())
# same per era-window
for lab, a, b in [("R2", "2025-07-31", "2026-11-22"), ("R3<02-15", "2026-11-23", "2028-02-14"), ("02-15..", "2028-02-15", "2028-12-31"),
                  ("2026 Feb15-Mar1", "2026-02-15", "2026-03-01"), ("2027 Feb15-Mar1", "2027-02-15", "2027-03-01")]:
    m = (g.index >= a) & (g.index <= b)
    print(f"{lab:16s} beta {wbeta(J,E,m)[0]:+.3f} beta_dm {wbeta(Jd,Ed,m)[0]:+.3f} corr(j,b0) {wbeta(J,B0,m)[1]:+.2f} corr(j,-b23) {wbeta(J,-B23,m)[1]:+.2f}  sd common err {E[m].mean(1).std():5.0f}  sd idio err {Ed[m].std():5.0f}")
# block bootstrap-free check: daily jleg by month sign, last 6 months
print("\nmonthly jleg k€/d"); print((g.jleg.resample("MS").mean()/1e3).round(1).tail(16).to_string())
