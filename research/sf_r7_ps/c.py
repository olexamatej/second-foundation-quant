"""(i) lead decomposition into day-level stance vs within-day allocation on decoded days;
(ii) simple gate-legal day rules around the switch (live-only)."""
import numpy as np, pandas as pd
q = pd.read_parquet('../sf_re_re4/out/q.parquet'); q['day'] = q.day.astype(str)
S = pd.read_parquet('/tmp/sfm_ps_S.parquet'); F = pd.read_parquet('/tmp/sfm_ps_F.parquet')
cr = pd.read_parquet('../sf_r4_cr/out/hours.parquet'); cr['day'] = cr.day.astype(str)
us = cr[['day', 'hour', 'ours']].rename(columns={'hour': 'h', 'ours': 'qu'})
s = S[['day', 'h', 's']]
L = ['aLLMighty aLLMonds', 'gex', 'nahé op(i)ce', 'Gaians']
print('=== 4. (leader - us) PnL on decoded days, split: day-level net stance vs within-day allocation; k€ (frictionless q*s)')
print('  day = 24*(mean qL - mean qU)*mean s ; within = rest')
for a, b, lab in [('2025-07-24', '2025-07-30', 'pre-wk'), ('2025-07-31', '2025-08-06', 'wk1'), ('2025-08-07', '2025-08-31', 'wk2-5'), ('2025-09-01', '2025-10-15', '09-01..10-15')]:
    out = []
    for t in L:
        x = q[(q.team == t) & (q.day >= a) & (q.day <= b)][['day', 'h', 'q']].merge(us, on=['day', 'h']).merge(s, on=['day', 'h'])
        x = x[x.groupby('day').h.transform('size') >= 23]
        x['dq'] = x.q - x.qu
        g = x.groupby('day')
        tot = (x.dq * x.s).sum(); day = (g.dq.mean() * g.s.mean() * g.size()).sum()
        out.append(f"{t[:8]} n{g.ngroups:2d} tot {tot/1e3:+6.1f} day {day/1e3:+6.1f} within {(tot-day)/1e3:+6.1f}")
    print(f"{lab:13s}", ' | '.join(out))
# (ii) day-level rules, full cap long/short all day, frictionless, per-MW units (EUR per MW of cap per day = 24*s*sign)
print('\n=== 5. simple day-level gate rules, EUR/MW-cap/day (= 24*sign*s_day), live-only, t in ()')
F = F.copy(); F['always_long'] = 1.0
F['sg_m010'] = np.sign(F.m010_1); F['sg_r7'] = np.sign(F.r7); F['sg_da1'] = -np.sign(F.da1 - F.da1.rolling(28).median())
for c in ['always_long', 'sg_m010', 'sg_r7', 'sg_da1']: F['p_' + c] = 24 * F[c] * F.s
def blk(a, b):
    z = F.loc[a:b]; r = []
    for c in ['always_long', 'sg_m010', 'sg_r7', 'sg_da1']:
        v = z['p_' + c].dropna(); r.append(f"{c}:{v.mean():+5.0f}({v.mean()/v.std()*np.sqrt(len(v)) if len(v)>1 else 0:+.1f})")
    return f"n{len(z):3d} " + ' '.join(r)
for a, b in [('2025-01-15', '2025-07-30'), ('2025-07-31', '2025-08-02'), ('2025-07-31', '2025-08-06'), ('2025-07-31', '2025-08-13'), ('2025-07-31', '2025-08-31'), ('2025-09-01', '2025-10-15'), ('2025-07-31', '2025-10-15')]:
    print(a, b, blk(a, b))
print('\nr7 and m010 sign around switch:'); print(F.loc['2025-07-27':'2025-08-08', ['s', 'm010_1', 'r7']].round(1).T.to_string())
