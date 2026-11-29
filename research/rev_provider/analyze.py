"""rev_provider analysis: increments over NEW (live 2a9c2b4) + per-provider revision informativeness.
  .venv/bin/python -I research/rev_provider/analyze.py > research/rev_provider/results.txt"""
import numpy as np, pandas as pd

R = pd.read_parquet("/tmp/rev_provider/rc.parquet")
S = pd.read_parquet("/tmp/rev_provider/sig.parquet")
X = pd.read_parquet("/tmp/rev_provider/resid.parquet")
FRESH = "2027-08-08"
VARS = ["A28", "A56", "B28", "B56", "C28", "C56", "Beq", "C56mix"]


def pnl(n, k=0.02, x=R):
    q, cp = x[n + "|q"], x[n + "|cp"]
    return (q * (x.rt - k * (q - x.q_own) - cp)).groupby(x.day).sum()


def tstat(x):
    x = x.dropna(); return x.mean() / x.std() * np.sqrt(len(x)) if len(x) > 2 and x.std() > 0 else np.nan


def st(x):
    x = x.dropna()
    if len(x) < 3:
        return f"n{len(x)}"
    ex5 = x.sort_values().iloc[:-5].mean()
    return f"n{len(x):3d} {x.mean():+7.0f} t{tstat(x):+5.2f} ex5{ex5:+7.0f} worst{x.min():+7.0f}"


sel = lambda s, a, b: s[(s.index >= a) & (s.index < b)]
print("=== validation: OWN re-clear level, NEW level")
for n in ("OWN", "NEW"):
    s = pnl(n); print(n, "hist", st(sel(s, "0", FRESH)), "| fresh", st(sel(s, FRESH, "9")))
print("days", R.day.nunique(), R.day.min(), R.day.max(), "fresh days", R[R.day >= FRESH].day.nunique())

P = [("R2a", "2025-07-31", "2026-04-01"), ("R2b", "2026-04-01", "2026-11-23"), ("R3 H1", "2026-11-23", "2027-04-01"),
     ("R3 H2", "2027-04-01", FRESH), ("HIST", "0", FRESH), ("FRESH", FRESH, "9")]
summary = []
for k in (0.02, 0.0087, 0.028):
    print(f"\n=== increment variant − NEW, k {k}")
    base = pnl("NEW", k)
    for v in VARS:
        d = pnl(v, k) - base
        print(f"{v:7s} " + " | ".join(f"{p} {st(sel(d, a, b))}" for p, a, b in P))
        if k == 0.02:
            h, fr = sel(d, "0", FRESH), sel(d, FRESH, "9")
            th, tf = tstat(h), tstat(fr)
            ex5 = h.sort_values().iloc[:-5].mean()
            tierA = th >= 2 and fr.mean() >= 0 and ex5 > 0
            tierB = np.sign(h.mean()) == np.sign(fr.mean()) and (th + tf) / np.sqrt(2) >= 2
            summary.append((v, h.mean(), th, fr.mean(), tf, ex5, h.min(), (th + tf) / np.sqrt(2), tierA, tierB,
                            sel(d, "2026-11-23", FRESH).mean(), tstat(sel(d, "2026-11-23", FRESH))))

print("\n=== verdict table (k 0.02)")
print("var      hist/d  t_hist  fresh/d t_fresh  ex5_hist worst_hist   z    TierA TierB  R3hist/d t")
for r in summary:
    print(f"{r[0]:7s} {r[1]:+7.0f} {r[2]:+6.2f} {r[3]:+8.0f} {r[4]:+6.2f} {r[5]:+8.0f} {r[6]:+9.0f} {r[7]:+5.2f}  {str(r[8]):5s} {str(r[9]):5s} {r[10]:+7.0f} {r[11]:+5.2f}")

print("\n=== R3 by month, increment k 0.02 (mean/day)")
base = pnl("NEW")
M = {}
for v in VARS:
    d = pnl(v) - base; d = d[d.index >= "2026-11-23"]
    M[v] = d.groupby(d.index.str[:7]).mean().round(0)
print(pd.DataFrame(M).to_string())
print("\nfresh worst/best days per variant:")
for v in VARS:
    d = sel(pnl(v) - base, FRESH, "9")
    print(v, "worst", round(d.min()), "best", round(d.max()), "ex5", round(d.sort_values().iloc[:-5].mean()))

# ---- diagnostic: per-provider revision informativeness
print("\n=== informativeness: corr(day revision, mean realised rt − R̂ over jump hours)")
X["res"] = X.rt - X.r_hat_ew
wh = X[(X.hour < 6) | (X.hour >= 18)].groupby("day").res.mean()
nh = X[X.hour < 6].groupby("day").res.mean()
lh = X[X.hour < 12].groupby("day").res.mean()
J = S.join(wh.rename("res_w")).join(nh.rename("res_n")).join(lh.rename("res_l"))
E = [("R2a", "2025-07-31", "2026-04-01"), ("R2b", "2026-04-01", "2026-11-23"), ("R3H1", "2026-11-23", "2027-04-01"),
     ("R3H2", "2027-04-01", FRESH), ("FRESH", FRESH, "2027-11-30")]
for tech, rcol in (("wind", "res_w"), ("wind", "res_n"), ("load", "res_l")):
    cols = [f"{tech}_rev{i}" for i in range(1, 5)] + [f"{tech}_revw28", f"{tech}_revw56"]
    if tech == "wind":
        J["wind_reveq"] = J[[f"wind_rev{i}" for i in range(1, 5)]].mean(1); cols.append("wind_reveq")
    else:
        J["load_reveq"] = J[[f"load_rev{i}" for i in range(1, 5)]].mean(1); cols.append("load_reveq")
    print(f"\n{tech} vs {rcol}")
    T = {}
    for e, a, b in E:
        x = J[(J.index >= a) & (J.index < b)].dropna(subset=[rcol])
        T[f"{e} n{len(x)}"] = {c: round(x[c].corr(x[rcol]), 3) for c in cols}
    print(pd.DataFrame(T).to_string())
print("\nmean trailing weights by era (N=56)")
for tech in ("wind", "load"):
    W = {}
    for e, a, b in E:
        x = S[(S.index >= a) & (S.index < b)]
        W[e] = {f"{tech}{i}": round(x[f"{tech}_w56_{i}"].mean(), 3) for i in range(1, 5)}
    print(pd.DataFrame(W).to_string())
print("\ncorr of signals with live signals (all days):")
print("wind jz56 vs live jz", round(S.jz56.corr(S.jz), 3), "| load jlz56 vs live jlz", round(S.jlz56.corr(S.jlz), 3), "| jlz_eq vs jlz", round(S.jlz_eq.corr(S.jlz), 3))
