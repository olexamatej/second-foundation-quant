"""Decode EQF at 180 MW from krejzac day PnL (PnL_d = sum_h q_dh s_dh exactly, lead180_reverse).
  .venv/bin/python -I research/opp180_els/decode.py > research/opp180_els/out_decode.txt
"""
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]; D = ROOT / "data/opp180_els"
EQF, US = "Els Quantre Fantàstics", "bahnaci.cz"
BLK = {"n00-05": range(0, 6), "m06-09": range(6, 10), "s10-15": range(10, 16), "e16-20": range(16, 21), "l21-23": range(21, 24)}

def tstat(x):
    x = np.asarray(x, float); x = x[np.isfinite(x)]
    return x.mean() / (x.std(ddof=1) / np.sqrt(len(x))) if len(x) > 2 else np.nan

T = pd.read_parquet(D / "teams.parquet"); H = pd.read_parquet(D / "khours.parquet")
P = H.pivot_table(index="day", columns="h", values="s")
Q = H.pivot_table(index="day", columns="h", values="q_us_k").fillna(0)
W = T.pivot_table(index="day", columns="team", values="pnl")
cap = T.groupby("day").cap.first(); reg = T.groupby("day").regime.first()
r3 = cap[cap == 180].index
e, u = W.loc[r3, EQF], W.loc[r3, US]
fb = P.loc[r3].sum(axis=1)  # full-buy per MW
print("== r3 (180 MW) data", r3.min(), r3.max(), len(r3), "complete days")
print("\n== monthly EUR/d: EQF, us, EQF-us (t), corr(EQF, us), corr(EQF, full_buy), EQF win-rate")
mo = pd.Series(r3.str[:7], index=r3)
for m, idx in mo.groupby(mo).groups.items():
    d = e[idx] - u[idx]
    print(f"{m} n={len(idx):3d} EQF {e[idx].mean():8.0f} us {u[idx].mean():8.0f} diff {d.mean():8.0f} ({tstat(d):5.2f}) "
          f"corr_us {np.corrcoef(e[idx], u[idx])[0,1]:5.2f} corr_fb {np.corrcoef(e[idx], fb[idx])[0,1]:5.2f} win {np.mean(e[idx]>0):.2f}")
d = e - u
print(f"ALL  EQF {e.mean():.0f} (t {tstat(e):.2f}) us {u.mean():.0f} (t {tstat(u):.2f}) diff {d.mean():.0f} (t {tstat(d):.2f})")
print("ex-top-5 EQF days:", e.drop(e.nlargest(5).index).mean().round(0), " top5 days:", e.nlargest(5).round(0).to_dict())

print("\n== by regime (r3): EQF, us, diff, n")
for g, idx in reg[r3].groupby(reg[r3]).groups.items():
    print(f"{g:15s} n={len(idx):3d} EQF {e[idx].mean():8.0f} us {u[idx].mean():8.0f} diff {(e[idx]-u[idx]).mean():8.0f} ({tstat(e[idx]-u[idx]):.2f})")
for per, lo, hi in [("Nov-Feb", "2026-11", "2027-02-31"), ("Mar-Apr", "2027-03", "2027-04-31"), ("May-Jun", "2027-05", "2027-06-31")]:
    idx = [x for x in r3 if lo <= x <= hi]
    print(per, {g: f"EQF {e[i].mean():.0f} us {u[i].mean():.0f} n{len(i)}" for g, i in pd.Series(reg[idx]).groupby(reg[idx]).groups.items()})

def blockfit(idx, y):
    X = np.column_stack([P.loc[idx, list(r)].sum(axis=1) for r in BLK.values()])
    b, *_ = np.linalg.lstsq(X, y[idx].values, rcond=None)
    res = y[idx].values - X @ b; s2 = res @ res / (len(idx) - X.shape[1])
    se = np.sqrt(np.diag(s2 * np.linalg.inv(X.T @ X)))
    r2 = 1 - res @ res / ((y[idx] - y[idx].mean()) ** 2).sum()
    return b, b / se, r2

print("\n== block average MW (pnl_d = sum_b MW_b * blocksum_b), t in (), R2")
for per, lo, hi in [("r2-60MW", "2025-07-31", "2026-11-22"), ("r3 Nov-Jan", "2026-11", "2027-01-31"), ("r3 Feb-Mar", "2027-02", "2027-03-31"),
                    ("r3 Apr", "2027-04", "2027-04-31"), ("r3 May-Jun", "2027-05", "2027-06-31"), ("r3 all", "2026-11", "2027-12")]:
    idx = [x for x in W.index if lo <= x <= hi and cap[x] == (60 if per.startswith("r2") else 180)]
    for tm in (EQF, US, "Meow"):
        b, t, r2 = blockfit(idx, W[tm])
        print(f"{per:11s} {tm[:12]:12s} " + " ".join(f"{k} {bb:+6.1f}({tt:+4.1f})" for k, bb, tt in zip(BLK, b, t)) + f"  R2 {r2:.2f}")
# exact our own block MW from logged q for comparison
print("\n== our actual logged mean MW by block (r3 May-Jun):",
      {k: round(Q.loc[[x for x in r3 if x >= "2027-05"], list(r)].values.mean(), 1) for k, r in BLK.items()})

print("\n== hourly where EQF beats us: per-hour coefficient fit of (EQF - us) pnl on hourly spreads, ridge, May-Jun and all r3")
for per, idx in [("all r3", list(r3)), ("May-Jun", [x for x in r3 if x >= "2027-05"])]:
    X = P.loc[idx].values; y = (e[idx] - u[idx]).values; lam = 50.0 * len(idx)
    b = np.linalg.solve(X.T @ X + lam * np.eye(24) * np.mean(np.diag(X.T @ X)) / len(idx), X.T @ y)
    print(per, "dMW by hour:", " ".join(f"{h}:{v:+.0f}" for h, v in enumerate(b)))
    # day-level: EQF - us vs full-buy
    print(per, "corr(EQF-us, full_buy)", round(np.corrcoef(y, P.loc[idx].sum(axis=1))[0, 1], 2),
          " corr(EQF-us, midday-mean minus rest)", round(np.corrcoef(y, P.loc[idx, list(range(9, 15))].mean(axis=1) - P.loc[idx].mean(axis=1))[0, 1], 2))
