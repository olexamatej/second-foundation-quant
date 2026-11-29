"""Leader-style stronger lag-1 (aLLMonds/gex PnL tracks am1/d2 more than ours): Ŝ' = ON + g·(ON − OFF), live proxy
(drift+thermal on ON as in q1data.shat; the extra overlay is added on top). Gate-legal (overlay uses D-1 00-11 spreads).
History counterpart: sf_r3 shows OFF−ON −476k (t −1.80) on 550 d, i.e. the overlay helps there; this checks g>0 live."""
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import numpy as np, pandas as pd
from q1data import shat, spreads, proxy_q
S = spreads().spread; SH, X = shat()
ix = S.index.intersection(SH.index); full = ix.floor("D").value_counts(); ix = ix[ix.floor("D").isin(full[full == 24].index)].sort_values()
ov = (X.on - X.off).reindex(ix).to_numpy()
def pnl(g):
    q = proxy_q(SH[ix].to_numpy() + g * ov); return pd.Series(q * S[ix].to_numpy() - 0.02 * q * q, index=ix).groupby(ix.floor("D")).sum()
b = pnl(0)
for g in (-0.5, 0.5, 1.0):
    d = pnl(g) - b
    for w, a in (("all", "2025-01-01"), ("P2 11-01..", "2025-11-01")):
        x = d[d.index >= pd.Timestamp(a, tz="UTC")]
        print(f"g {g:+.1f} {w:10s} n {len(x)} Δ {x.sum()/1e3:+.1f}k t {x.mean()/x.std()*np.sqrt(len(x)):+.2f}")
