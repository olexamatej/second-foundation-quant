"""rev_jumpsize analysis: increments over BASE (= audit NEW, live 2a9c2b4) from /tmp/rev_jumpsize/h2h.parquet.
  .venv/bin/python -I research/rev_jumpsize/analyze.py > research/rev_jumpsize/results.txt
"""
import numpy as np, pandas as pd

T = pd.read_parquet("/tmp/rev_jumpsize/h2h.parquet")
BASE = "1|1|1|1|6|18|1"
R180, FRESH, H2 = "2026-11-23", "2027-08-08", "2027-04-01"
CANDS = [("WF", "WF"), ("XN", "1|1|1|1|8|18|1"), ("XE", "1|1|1|1|6|16|1"), ("XNE", "1|1|1|1|8|16|1"),
         ("WF-F1", "WF-F1"), ("WF-F2", "WF-F2"), ("XNE-F1", "1|1|1|1|8|16|0.5")]
DIAG = [("S-N", "S-N"), ("S-E", "S-E"), ("S-L", "S-L"), ("S-D", "S-D")] + \
       [(f"{t}x{m:g}", "|".join(f"{(m if i == ti else 1):g}" for i in range(4)) + "|6|18|1")
        for ti, t in enumerate("NELD") for m in (0.5, 0.75, 1.25, 1.5)]


def daily(col, k=0.02, x=T):
    q, cp = x[col + "#q"], x[col + "#cp"]
    return (q * (x.rt - k * (q - x.q_own) - cp)).groupby(x.day).sum(min_count=1)


def inc(col, k=0.02, cap180=False):
    if not cap180:
        return (daily(col, k) - daily(BASE, k)).dropna()
    pre = T[T.day < R180]
    return (daily("@180:" + col, k, pre) - daily("@180:" + BASE, k, pre)).dropna()


def st(x):
    x = x.dropna()
    if len(x) < 3 or x.std() == 0:
        return dict(n=len(x), mean=x.mean() if len(x) else np.nan, t=np.nan, ex5=np.nan, worst=x.min() if len(x) else np.nan)
    return dict(n=len(x), mean=x.mean(), t=x.mean() / x.std() * np.sqrt(len(x)), ex5=x.sort_values().iloc[:-5].mean(), worst=x.min())


def fmt(s): return f"n{s['n']:3d} {s['mean']:+7.0f} t{s['t']:+5.2f} ex5{s['ex5']:+7.0f} worst{s['worst']:+8.0f}"


def sel(s, a, b): return s[(s.index >= a) & (s.index < b)]


out = {}
print("validation: BASE level/day R3 ..08-07", round(sel(daily(BASE), R180, FRESH).mean()), " fresh", round(sel(daily(BASE), FRESH, "9999").mean()),
      "| days", T.day.nunique(), T.day.min(), T.day.max())
for name, col in CANDS + DIAG:
    d = inc(col)
    hist, fresh = sel(d, "0", FRESH), sel(d, FRESH, "9999")
    sh, sf = st(hist), st(fresh)
    z = (sh["t"] + sf["t"]) / np.sqrt(2)
    tierA = sh["t"] >= 2 and sf["mean"] >= 0 and sh["ex5"] > 0
    tierB = np.sign(sh["mean"]) == np.sign(sf["mean"]) and z >= 2
    out[name] = dict(col=col, hist=sh, fresh=sf, z=z, A=tierA, B=tierB)
    print(f"\n=== {name} ({col})  hist {fmt(sh)} | FRESH {fmt(sf)} | z {z:+.2f} | TierA {tierA} TierB {tierB}")
    print(f"  R2a@60 {fmt(st(sel(d, '0', '2026-04-01')))} | R2b@60 {fmt(st(sel(d, '2026-04-01', R180)))}")
    d8 = inc(col, cap180=True)
    print(f"  R2a@180 {fmt(st(sel(d8, '0', '2026-04-01')))} | R2b@180 {fmt(st(sel(d8, '2026-04-01', R180)))}")
    print(f"  R3 H1 {fmt(st(sel(d, R180, H2)))} | R3 H2 {fmt(st(sel(d, H2, FRESH)))} | R3 ..08-07 {fmt(st(sel(d, R180, FRESH)))}")
    r3 = sel(d, R180, "9999")
    print("  R3 by month:", " ".join(f"{m}:{v/1e3:+.1f}k" for m, v in r3.groupby(r3.index.str[:7]).mean().items()))
    for k in (0.0087, 0.028):
        dk = inc(col, k)
        print(f"  k {k}: hist {fmt(st(sel(dk, '0', FRESH)))} | FRESH {fmt(st(sel(dk, FRESH, '9999')))}")
    if name in ("WF", "XNE", "WF-F1", "WF-F2", "S-D", "Dx1.5"):
        qa = T[col + "#q"].abs().groupby(T.day).mean() - T[BASE + "#q"].abs().groupby(T.day).mean()
        print(f"  mean |q| delta vs BASE (MW): hist {sel(qa, '0', FRESH).mean():+.1f} fresh {sel(qa, FRESH, '9999').mean():+.1f}")

print("\n=== risk (R3 to 09-21, real cap): level series")
for name, col in [("BASE", BASE)] + CANDS[:4]:
    s = sel(daily(col), R180, "9999"); c = s.cumsum()
    print(f"{name:6s} mean {s.mean():+7.0f} sd {s.std():6.0f} sharpe {s.mean()/s.std():.3f} maxDD {(c-c.cummax()).min()/1e3:6.0f}k worst {s.min()/1e3:6.0f}k")
pd.to_pickle(out, "/tmp/rev_jumpsize/summary.pkl")
