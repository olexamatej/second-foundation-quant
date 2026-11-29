"""Cross-team structure of daily PnL: correlation matrices (r3 all / Dec-Feb / Mar-Apr / May-Jun), clusters,
lead-lag (who follows whom), exact-PnL twins, monthly EUR/day per team.  -> out_corr.txt"""
import sys, numpy as np, pandas as pd
from scipy.cluster.hierarchy import linkage, fcluster
from scipy.spatial.distance import squareform
sys.path.insert(0, __file__.rsplit("/", 1)[0]); from load import load, US
S, Q0, P, M = load()
r3 = M.index[M.cap == 180]; P3 = P.loc[r3]
AB = {t: t[:10] for t in P.columns}
W = {"r3 all": (r3[0], r3[-1]), "Dec-Feb": ("2026-11-23", "2027-02-28"), "Mar-Apr": ("2027-03-01", "2027-04-30"),
     "May-Jun": ("2027-05-01", "2027-06-28")}
out = []
def p(*a): out.append(" ".join(str(x) for x in a))
p(f"data: krejzac days {r3[0]}..{r3[-1]} (n {len(r3)}, cap 180, all complete)")
# monthly EUR/day
mon = P3.groupby(P3.index.str[:7]).mean() / 1e3
order = P3.sum().sort_values(ascending=False).index
p("\n== k EUR/day by month (r3), sorted by r3 total")
p(f"{'team':12s} " + " ".join(f"{m[2:]:>6s}" for m in mon.index) + "   r3tot  MJ/day  t_MJ")
mj = P3.loc[W["May-Jun"][0]:]
for t in order:
    x = mj[t]; tt = x.mean() / x.std() * np.sqrt(len(x))
    p(f"{AB[t]:12s} " + " ".join(f"{v:6.1f}" for v in mon[t]) + f"  {P3[t].sum()/1e3:6.0f}  {x.mean()/1e3:6.1f}  {tt:5.1f}")
fld = P3.drop(columns=US).sum(axis=1)
p(f"{'FIELD(ex us)':12s} " + " ".join(f"{v:6.1f}" for v in fld.groupby(fld.index.str[:7]).mean() / 1e3) + f"  {fld.sum()/1e3:6.0f}")
p(f"{'median team':12s} " + " ".join(f"{v:6.1f}" for v in P3.median(axis=1).groupby(P3.index.str[:7]).mean() / 1e3))

def clusters(C, thr=0.5):
    D = 1 - C.fillna(0).values; np.fill_diagonal(D, 0); D = (D + D.T) / 2
    Z = linkage(squareform(np.clip(D, 0, 2)), "average"); lab = fcluster(Z, 1 - thr, "distance")
    g = {}
    for t, l in zip(C.index, lab): g.setdefault(l, []).append(t)
    return sorted(g.values(), key=len, reverse=True)

for name, (a, b) in W.items():
    X = P3.loc[a:b]; C = X.corr()
    p(f"\n== {name} {a}..{b} n {len(X)}: clusters at avg-link corr>=0.5")
    for g in clusters(C):
        if len(g) > 1:
            sub = C.loc[g, g].values; m = (sub.sum() - len(g)) / (len(g) ** 2 - len(g))
            p(f"  [{len(g)} mean r {m:+.2f}] " + ", ".join(g))
    p("  singletons: " + ", ".join(g[0] for g in clusters(C) if len(g) == 1))
    p(f"  corr with us: " + ", ".join(f"{AB[t]} {C.loc[t, US]:+.2f}" for t in C[US].drop(US).sort_values(ascending=False).index[:8]))
    p(f"  corr with field(ex self): " + ", ".join(f"{AB[t]} {np.corrcoef(X[t], X.drop(columns=t).sum(axis=1))[0,1]:+.2f}" for t in order[:10]))

# full matrices r3 and May-Jun for top-12
top = list(order[:12])
for name in ("r3 all", "May-Jun"):
    a, b = W[name]; C = P3.loc[a:b, top].corr()
    p(f"\n== corr matrix {name} (top 12 by r3 pnl)")
    p(" " * 11 + " ".join(f"{AB[t][:5]:>5s}" for t in top))
    for t in top: p(f"{AB[t]:10s} " + " ".join(f"{C.loc[t, u]:+.2f}" for u in top))

# lead-lag: corr(pnl_A(d), pnl_B(d+1)) minus reverse; daily pnl is position*spread so lead-lag means B uses A's info late
p("\n== lead-lag (r3): corr(A_d, B_{d+1}) and (A_d, B_{d+2}); top |diff| pairs (A leads B)")
X = P3[top]; rows = []
for A in top:
    for B in top:
        if A == B: continue
        c1 = X[A].corr(X[B].shift(-1)); c2 = X[A].corr(X[B].shift(-2)); c0 = X[A].corr(X[B])
        rows.append((A, B, c0, c1, c2))
LL = pd.DataFrame(rows, columns=["A", "B", "c0", "c1", "c2"]).sort_values("c1", key=abs, ascending=False)
for r in LL.head(10).itertuples(): p(f"  {AB[r.A]:10s} -> {AB[r.B]:10s} same {r.c0:+.2f} lag1 {r.c1:+.2f} lag2 {r.c2:+.2f}")
p(f"  (null sd of lag corr ~ {1/np.sqrt(len(X)):.2f})")

# exact twins: days with |pnl_a - pnl_b| < 1 EUR and |pnl|>100
p("\n== exact-PnL twin days (|diff|<1 EUR, |pnl|>100), r3 by period")
rows = []
for i, A in enumerate(P3.columns):
    for B in P3.columns[i + 1:]:
        d = ((P3[A] - P3[B]).abs() < 1) & (P3[A].abs() > 100)
        if d.sum() >= 3:
            rows.append((A, B, d.sum(), d.loc[:"2027-02-28"].sum(), d.loc["2027-03-01":"2027-04-30"].sum(), d.loc["2027-05-01":].sum()))
for r in sorted(rows, key=lambda r: -r[2]): p(f"  {r[0]:22s} {r[1]:22s} tot {r[2]:3d}  DJF {r[3]:3d} MA {r[4]:3d} MJ {r[5]:3d}")
open(__file__.rsplit("/", 1)[0] + "/out_corr.txt", "w").write("\n".join(out) + "\n"); print("\n".join(out))
