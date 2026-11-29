"""Why did Gaians / Shift Happens / Pastikari / gex stop working after April?  Per-team PnL attribution by
style component (beta_k*X_dk, betas fitted per period) Mar-Apr vs May vs Jun, and the monthly return of each pure
style feature (X_dk = EUR/day of holding 1 MW per unit feature).  -> out_regime.txt"""
import sys, numpy as np, pandas as pd
sys.path.insert(0, __file__.rsplit("/", 1)[0]); from load import load, US; import feats as F
S, Q0, P, M = load(); r3 = M.index[M.cap == 180]; P3 = P.loc[r3]
f = F.build(S, r3); XX = F.X(S, r3, f); K = list(f)
out = []
def p(*a): out.append(" ".join(str(x) for x in a))
p("== pure style feature returns, EUR/day per 1 MW-per-unit (mean X_dk by month; shape14/mom7/fcdev per 10 EUR, wind per GW)")
mon = r3.str[:7]
p(f"{'month':8s} " + " ".join(f"{k[-8:]:>9s}" for k in K))
for m, g in XX.groupby(mon): p(f"{m:8s} " + " ".join(f"{v:+9.0f}" for v in g.mean()))
PER = {"MA": ("2027-03-01", "2027-04-30"), "May": ("2027-05-01", "2027-05-31"), "Jun": ("2027-06-01", "2027-06-28")}
TEAMS = ["Gaians", "Shift Happens", "Pastikari", "gex", "Els Quantre Fantàstics", "Meow", "Mixstars", "Optimize to Monetize", US]
p("\n== attribution k EUR/day: betas fitted on Mar-Jun jointly per team (stable style), applied per period")
for t in TEAMS:
    d = XX.loc["2027-03-01":]; y = P3[t].loc["2027-03-01":].values
    be, tt, r2 = F.ols(d, y)
    p(f"\n{t} (R2 {r2:.2f}) betas: " + " ".join(f"{k[-6:]} {b:+.0f}({z:+.1f})" for k, b, z in zip(K, be, tt)))
    for per, (a, b) in PER.items():
        dd = XX.loc[a:b]; att = (dd.values * be).mean(0) / 1e3; act = P3[t].loc[a:b].mean() / 1e3
        p(f"   {per:4s} actual {act:+6.1f} fit {att.sum():+6.1f} | " + " ".join(f"{k[-6:]} {v:+5.1f}" for k, v in zip(K, att)))
    # style drift: betas MA vs MJ separately
    bA, tA, _ = F.ols(XX.loc["2027-03-01":"2027-04-30"], P3[t].loc["2027-03-01":"2027-04-30"].values)
    bB, tB, _ = F.ols(XX.loc["2027-05-01":], P3[t].loc["2027-05-01":].values)
    p("   drift MA->MJ: " + " ".join(f"{k[-6:]} {a:+.0f}->{b:+.0f}" for k, a, b in zip(K, bA, bB)))
open(__file__.rsplit("/", 1)[0] + "/out_regime.txt", "w").write("\n".join(out) + "\n"); print("\n".join(out))
