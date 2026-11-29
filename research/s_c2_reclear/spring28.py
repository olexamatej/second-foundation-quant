"""Sanity: Feb-Mar 2028 (no curves) linear proxy inc = dq*s - K*dq*(q0+dq), K 0.0195/0.03, same leg defs (S8 part gated months 4-9 -> off in Mar)."""
import numpy as np, pandas as pd
h = pd.read_parquet('/tmp/sfk/trs_hourly.parquet').sort_values(['day','h'])
m = h[h.h.between(8, 15)]; dm = m.groupby('day').agg(se=('se','mean'), sdx=('sd','max'))
dm = dm.reindex(pd.date_range(dm.index.min(), dm.index.max()).strftime('%Y-%m-%d')); dm['b3'] = dm.se.rolling(3).mean().shift(2)
h['b3'] = h.day.map(dm.b3); h['sdx'] = h.day.map(dm.sdx)
w = np.where(h.sd >= 0.3, h.sd / h.sdx.clip(lower=0.3), 0); base = np.nan_to_num(h.b3 * w)
L = {'C2_12': np.clip(-12*base, -60, 60), 'C2_8': np.clip(-8*base, -60, 60)}
h = h[h.s.notna() & h.q0.notna()]; L = {k: v[h.index] if False else pd.Series(v, index=pd.read_parquet('/tmp/sfk/trs_hourly.parquet').sort_values(['day','h']).index).loc[h.index] for k, v in L.items()}
cap = np.where(h.day < '2026-11-23', 60, 180); sc = cap / 180
for lab, a, b in [('Feb-Mar28', '2028-02-01', '2028-04-01'), ('Mar28', '2028-03-01', '2028-04-01'), ('Mar27 (cmp, proxy)', '2027-03-01', '2027-04-01')]:
    sel = (h.day >= a) & (h.day < b)
    for n, v in L.items():
        dq = (np.clip(h.q0 + v*sc, -cap, cap) - h.q0)
        for K in (0.0195, 0.03):
            inc = (dq*h.s - K*dq*(h.q0+dq))[sel].groupby(h.day[sel]).sum()
            print(f"{lab:18s} {n:6s} K{K} n{len(inc)} {inc.mean():+7.0f} t{inc.mean()/inc.std()*np.sqrt(len(inc)):+5.2f} worst {inc.min():+7.0f} mean|dq| {dq[sel].abs().mean():.1f}")
