"""Score: Δ vs OWN re-clear per window (copied from s_c2_reclear/score.py)."""
from pathlib import Path
import numpy as np, pandas as pd
R = pd.read_parquet(Path(__file__).parent / "reclear.parquet")
NAMES = ["V1", "V2", "V3", "V4"]
def daily(n, k):
    q, cp = R[n + "|q"], R[n + "|cp"]; return (q * (R.rt - k * (q - R.q_own) - cp)).groupby(R.day).sum()
def st(x):
    x = x.dropna(); t = x.mean() / x.std() * np.sqrt(len(x)); mo = x.groupby(x.index.str[:7]).mean()
    w = x.nsmallest(3)
    return f"n{len(x):4d} {x.mean():+7,.0f} t{t:+5.2f} ex5{x.sort_values().iloc[:-5].mean():+7,.0f} worst {' '.join(f'{d[5:]}:{v/1e3:+.1f}k' for d,v in w.items())} mo+{(mo>0).sum()}/{len(mo)} [{' '.join(f'{v/1e3:+.1f}' for v in mo.values)}]", t, len(x)
W = [("S26 60MW", "2026-05-06", "2026-10-01"), ("S27 180MW", "2027-04-01", "2027-10-01"), ("new60 S27", "2027-08-02", "2027-10-01"),
     ("W26/27 info", "2026-11-23", "2027-04-01"), ("OctDec27 info", "2027-10-01", "2027-12-20"), ("Apr-Oct26 R2 info", "2026-04-01", "2026-11-23")]
for k in (0.02, 0.028):
    print(f"\n== k={k} Δ vs OWN re-clear EUR/d")
    base = daily("OWN", k)
    for n in NAMES:
        x = daily(n, k) - base; ts = []
        for lab, a, b in W:
            s, t, nn = st(x[(x.index >= a) & (x.index < b)]); print(f"{n:6s} {lab:18s} {s}")
            if lab.startswith("S2"): ts.append(t)
        print(f"{n:6s} z(S26,S27)={sum(ts)/np.sqrt(2):+.2f}  mean|leg| S27 {R.loc[(R.day>='2027-04-01')&(R.day<'2027-10-01'), n+'|leg'].abs().mean():.1f} MW")
