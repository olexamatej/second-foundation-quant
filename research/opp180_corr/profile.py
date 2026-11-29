"""Implied positions from day PnL (PnL_d = sum_h q_dh s_dh exactly): y_d = sum_k beta_k X_dk.
beta_k = MW held per unit feature k. Per team per period, and for the FIELD (sum of 20 teams ex us) per month.
-> out_profile.txt"""
import sys, numpy as np, pandas as pd
sys.path.insert(0, __file__.rsplit("/", 1)[0]); from load import load, US; import feats as F
S, Q0, P, M = load(); r3 = M.index[M.cap == 180]; P3 = P.loc[r3]
f = F.build(S, r3); XX = F.X(S, r3, f); K = list(f)
PER = {"DJF": ("2026-11-23", "2027-02-28"), "MA": ("2027-03-01", "2027-04-30"), "MJ": ("2027-05-01", "2027-06-28")}
out = []
def p(*a): out.append(" ".join(str(x) for x in a))
p(f"features (MW per unit): {K}; fcdev/shape14/mom7 per 10 EUR/MWh, wind_lvl per GW above 4")
p("check: spread vs fcdev hourly corr r3 = %.2f" % np.corrcoef(np.nan_to_num(f['fcdev'].ravel()), S.loc[r3].values.ravel())[0, 1])
# our book as sanity: we know q0 exactly
q = Q0.loc[r3].values
p("check our true mean q by block: " + " ".join(f"{b} {q[:, list(h)].mean():+.0f}" for b, h in F.BLK.items()))
teams = list(P3.sum().sort_values(ascending=False).index)
for per, (a, b) in PER.items():
    d = XX.loc[a:b]
    p(f"\n== {per} {a}..{b} n {len(d)}: betas (t) | R2")
    p(f"{'team':12s} " + " ".join(f"{k[-7:]:>12s}" for k in K) + "    R2")
    for t in teams + ["FIELD"]:
        y = (P3.drop(columns=US).sum(axis=1) if t == "FIELD" else P3[t]).loc[a:b].values
        be, tt, r2 = F.ols(d, y)
        p(f"{t[:12]:12s} " + " ".join(f"{x:+6.0f}({z:+4.1f})" for x, z in zip(be, tt)) + f"  {r2:.2f}")
# field monthly: block net + signal loadings, and attribution of field pnl by component
p("\n== FIELD (20 teams ex us) by month: betas and attributed EUR/day by component (beta_k * X_dk)")
fld = P3.drop(columns=US).sum(axis=1)
mon = r3.str[:7]
for m in sorted(set(mon)):
    d = XX[mon == m]; y = fld[mon == m].values
    be, tt, r2 = F.ols(d, y); att = (d.values * be).mean(0) / 1e3
    p(f"{m} n{len(d):3d} R2 {r2:.2f} | " + " ".join(f"{k[-6:]} {x:+5.0f}({z:+.1f})" for k, x, z in zip(K, be, tt)))
    p(f"{'':7s} pnl {y.mean()/1e3:+6.1f}k/d attr: " + " ".join(f"{k[-6:]} {a:+6.1f}" for k, a in zip(K, att)))
open(__file__.rsplit("/", 1)[0] + "/out_profile.txt", "w").write("\n".join(out) + "\n"); print("\n".join(out))
