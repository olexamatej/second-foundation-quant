import numpy as np, pandas as pd
h = pd.read_parquet('recon.parquet'); h = h[(h.day >= '2027-10-01') & (h.day <= '2028-04-25')]
print('coverage', {c: round(h[c].notna().mean(), 2) for c in ['v2', 'spre', 'spost', 'sh_log', 'jz', 'b2', 'bv2']})
d = h.groupby('day').agg(b2=('b2', 'mean'), bv2=('bv2', 'first'), ba=('ba', 'mean'), bar=('bar', 'first'))
print('bias recon vs log corr', d[['b2', 'bv2']].corr().iloc[0, 1].round(2), d[['ba', 'bar']].corr().iloc[0, 1].round(2), (d.b2 - d.bv2).abs().median().round(1))
print('shape log vs own corr', h[['sh_log', 'sh14']].corr().iloc[0, 1].round(3))
m = h.dropna(subset=['qhat', 'q'])
print('net recon: corr', m[['qhat', 'q']].corr().iloc[0, 1].round(3), 'mid', m[m.h.between(8, 15)][['qhat', 'q']].corr().iloc[0, 1].round(3), 'MAE', (m.qhat - m.q).abs().mean().round(1), 'n', len(m))
