"""rev_timing stats -> out_analyze.txt.  .venv/bin/python -I research/rev_timing/analyze.py"""
import numpy as np, pandas as pd
R = pd.read_parquet("/home/dev/projects/personal/second-foundation-quant/data/rev_timing/rev.parquet")
A = pd.read_parquet("/tmp/audit2a9/h2h.parquet")

def pnl(n, x=R, k=0.02):
    q, cp = x[n + "|q"], x[n + "|cp"]
    return (q * (x.rt - k * (q - x.q_own) - cp)).groupby(x.day).sum()
def st(x):
    x = x.dropna()
    if len(x) < 3:
        return "n/a"
    t = x.mean() / x.std() * np.sqrt(len(x)); ex5 = x.sort_values().iloc[:-5].mean()
    return f"n{len(x):3d} {x.mean():+6.0f} t{t:+5.2f} ex5{ex5:+6.0f} worst{x.min():+7.0f}"
def tv(x):
    x = x.dropna(); return x.mean() / x.std() * np.sqrt(len(x))

print("=== validation")
o, act = pnl("OWN"), R.groupby("day").actual.first()
print(f"OWN re-clear vs actual: corr {np.corrcoef(o, act.loc[o.index])[0,1]:.4f}, {o.mean():+.0f} vs {act.mean():+.0f}")
j = R.merge(A[["t", "NEW|q", "NEW|cp"]], on="t", suffixes=("", "_a"))
print(f"NEW vs audit NEW on {len(j)} h: max|dq| {np.abs(j['NEW|q']-j['NEW|q_a']).max():.3g}, max|dcp| {np.abs(j['NEW|cp']-j['NEW|cp_a']).max():.3g}")
print("NEW level:", st(pnl("NEW")))

W = [("R2a 60MW", "2025-07-31", "2026-04-01"), ("R2b 60MW", "2026-04-01", "2026-11-23"), ("R3 180MW", "2026-11-23", "9999"),
     ("R3 H1 ..03-31", "2026-11-23", "2027-04-01"), ("R3 H2 04-01..07-01", "2027-04-01", "9999"), ("HIST all", "0", "9999")]
sel = lambda s, a, b: s[(s.index >= a) & (s.index < b)]
for arm in ("P1", "P2", "F1", "F2"):
    print(f"\n=== {arm} − NEW (k 0.02)")
    d = pnl(arm) - pnl("NEW")
    for nm, a, b in W:
        print(f"  {nm:20s} {st(sel(d, a, b))}")
    r3 = sel(d, "2026-11-23", "9999")
    print("  R3 by month:", " ".join(f"{m}:{v:+.0f}" for m, v in r3.groupby(r3.index.str[:7]).mean().items()))
    print("  k sens (HIST all / R3):", " | ".join(f"k{k}: {tv(pnl(arm,k=k)-pnl('NEW',k=k)):+.2f} / {tv(sel(pnl(arm,k=k)-pnl('NEW',k=k),'2026-11-23','9999')):+.2f} "
                                                f"({(pnl(arm,k=k)-pnl('NEW',k=k)).mean():+.0f})" for k in (0.0087, 0.02, 0.028)))
    print(f"  mean|q| arm {R[arm+'|q'].abs().mean():.1f} vs NEW {R['NEW|q'].abs().mean():.1f} MW; mean|shift| {R['sh_'+('P1' if arm=='F2' else arm)].abs().mean()*(0.5 if arm=='F2' else 1):.2f} EUR")
    print("  FRESH 2027-08-08+: N/A (no vintage data on disk without a game-API call)")
