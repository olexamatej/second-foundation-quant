"""Decoded daily net stance (mean q/cap) per team, gate features, crowd vs spread."""
import numpy as np, pandas as pd
q = pd.read_parquet('../sf_re_re4/out/q.parquet')
S = pd.read_parquet('/tmp/sfm_ps_S.parquet')
TOP = ['aLLMighty aLLMonds', 'gex', 'Els Quantre Fantàstics', 'fritezovane opice', '2Good2BeTrue', 'nahé op(i)ce', 'Gaians']
q['f'] = q.q / q.cap
st = q.groupby(['team', 'day']).agg(f=('f', 'mean'), n=('f', 'size')).reset_index()
st = st[st.n >= 20]
piv = st.pivot(index='day', columns='team', values='f')
# our stance from logged pnl? use crowd file 'ours'
cr = pd.read_parquet('../sf_r4_cr/out/hours.parquet')
cr['day'] = cr.day.astype(str)
ours = cr.groupby('day').apply(lambda g: (g.ours / g.cap).mean()); piv['us'] = ours
crowd = cr.groupby('day').agg(net=('net', 'mean'), crowd=('crowd', 'mean'), cap=('cap', 'first'))
# daily market
dm = S.groupby('day').agg(s=('s', 'mean'), da=('da', 'mean'))
m010 = S[S.h <= 10].groupby('day').s.mean()
days = sorted(dm.index)
F = pd.DataFrame(index=days)
F['s'] = dm.s; F['da'] = dm.da
F['m010_1'] = m010.shift(1).reindex(days)  # D-1 00..10 mean (gate-known)
# realised daily mean spread D-2 fully known; D-1 known to 10. recent 7d: days D-7..D-2 full + D-1 morning
sd = dm.s
F['r7'] = sd.shift(2).rolling(6).mean()  # D-7..D-2
F['da1'] = dm.da.shift(1)  # D-1 DA known at gate? D-1 DA is published D-2, yes known
F['da0'] = dm.da  # D DA cleared after gate -> NOT gate-legal, only diagnostic
F = F.join(crowd)
W = F.loc['2025-07-10':'2025-09-15'].join(piv)
cols = ['aLLMighty aLLMonds', 'gex', 'Els Quantre Fantàstics', 'nahé op(i)ce', 'Gaians', 'us']
print('=== 2a. decoded daily net stance (mean q/cap, + = long); blank = not decoded. market s = daily mean spread')
show = W.loc['2025-07-24':'2025-08-31', ['s', 'm010_1', 'r7', 'da1', 'net'] + cols + ['fritezovane opice', '2Good2BeTrue']]
print(show.round(2).rename(columns=lambda c: c[:8]).to_string())
print('\n=== 2b. mean stance by block (decoded days, n)')
for a, b in [('2025-07-10', '2025-07-23'), ('2025-07-24', '2025-07-30'), ('2025-07-31', '2025-08-06'), ('2025-08-07', '2025-08-13'), ('2025-08-14', '2025-08-31'), ('2025-09-01', '2025-10-15')]:
    s = F.loc[a:b].join(piv)
    print(a[5:], b[5:], ' '.join(f"{c[:6]}:{s[c].mean():+.2f}/{s[c].notna().sum()}" for c in cols), f"| crowd net MW {s.net.mean():+.0f} s {s.s.mean():+.1f}")
# 2c: stance ~ gate features, pooled over teams, 20MW (05-16..07-30) vs 60 (07-31..10-15) with switch dummy
import itertools
L = st.merge(F.reset_index().rename(columns={'index': 'day'}), on='day')
L = L[L.team.isin(cols[:-1])]
L['post'] = (L.day >= '2025-07-31').astype(float)
L['first4w'] = ((L.day >= '2025-07-31') & (L.day <= '2025-08-27')).astype(float)
L['sgn_m'] = np.sign(L.m010_1); L['sgn_r7'] = np.sign(L.r7)
L = L.dropna(subset=['m010_1', 'r7', 'da1'])
# own D-1 pnl sign: from teams.json daily
import json
D = json.load(open('/tmp/sfm/teams.json')); id2n = {t['team_id']: t['team_name'] for t in D['teams']}
pp = []
for x in D['daily']:
    p = dict(x['published_pnl_eur']) if isinstance(x['published_pnl_eur'], list) else x['published_pnl_eur']
    for k, v in p.items(): pp.append((id2n.get(k), x['day'], v / x['cap_mw']))
pp = pd.DataFrame(pp, columns=['team', 'day', 'pnl']).sort_values('day')
pp['pnl1'] = pp.groupby('team').pnl.shift(1)  # D-1 pnl is NOT fully gate-known (D-1 hours 11-23 unknown), so treat as D-2
pp['pnl2'] = pp.groupby('team').pnl.shift(2)
L = L.merge(pp[['team', 'day', 'pnl2']], on=['team', 'day'], how='left')
def ols(df, y, X, cl='day'):
    d = df.dropna(subset=[y] + X); Xm = np.column_stack([np.ones(len(d))] + [d[c].values for c in X]); yv = d[y].values
    b, *_ = np.linalg.lstsq(Xm, yv, rcond=None); r = yv - Xm @ b
    XtXi = np.linalg.inv(Xm.T @ Xm); g = pd.Series(range(len(d)), index=d.index).groupby(d[cl].values)
    meat = sum(np.outer(Xm[i].T @ r[i], Xm[i].T @ r[i]) for i in [ix.values for _, ix in g])
    se = np.sqrt(np.diag(XtXi @ meat @ XtXi)); r2 = 1 - r.var() / yv.var()
    return pd.DataFrame({'b': b, 't': b / se}, index=['const'] + X).round(3), r2, len(d)
for z in ['m010_1', 'r7', 'da1', 'pnl2']: L[z + '_z'] = (L[z] - L[z].mean()) / L[z].std()
X = ['m010_1_z', 'r7_z', 'da1_z', 'pnl2_z', 'post', 'first4w']
print('\n=== 2c. pooled stance f ~ gate features (team-days, day-clustered t), 05-16..10-15, 5 leaders')
b, r2, n = ols(L, 'f', X); print(b.T.to_string(), f'\nR2 {r2:.3f} n {n}')
for ph, sub in [('20MW', L[L.post == 0]), ('60MW', L[L.post == 1]), ('60 first4w', L[L.first4w == 1])]:
    b, r2, n = ols(sub, 'f', ['m010_1_z', 'r7_z', 'da1_z', 'pnl2_z']); print(ph, 'R2', round(r2, 3), 'n', n, ' '.join(f"{i}:{r.b:+.3f}({r.t:+.1f})" for i, r in b.iterrows()))
print('\n per-team 60MW first4w mean f, and mean over rest of 60MW, and hit of sign(f) vs sign(s)')
for t, g in L.groupby('team'):
    a = g[g.first4w == 1]; c = g[(g.post == 1) & (g.first4w == 0)]; z = g[g.post == 0]
    print(f"{t[:10]:10s} 20MW f {z.f.mean():+.2f} (n{len(z)})  first4w {a.f.mean():+.2f} (n{len(a)})  rest60 {c.f.mean():+.2f} (n{len(c)})  "
          f"daily sign hit 20/4w/rest {np.mean(np.sign(z.f)==np.sign(z.s)):.2f}/{np.mean(np.sign(a.f)==np.sign(a.s)):.2f}/{np.mean(np.sign(c.f)==np.sign(c.s)):.2f}")
# 3: crowd vs realised spread in window
print('\n=== 3. market: daily mean spread and crowd net by block; corr(day crowd net, day spread)')
for a, b in [('2025-05-16', '2025-07-30'), ('2025-07-31', '2025-08-31'), ('2025-09-01', '2025-10-31')]:
    s = F.loc[a:b].dropna(subset=['net', 's'])
    print(a, b, f"n {len(s)} mean s {s.s.mean():+.2f} (t {s.s.mean()/s.s.std()*np.sqrt(len(s)):+.2f}) share s>0 {np.mean(s.s>0):.2f}  crowd net {s.net.mean():+.0f} MW  corr(net,s) {s[['net','s']].corr().iloc[0,1]:+.2f}  corr(net, s - m010) n/a")
L.to_parquet('/tmp/sfm_ps_L.parquet'); F.to_parquet('/tmp/sfm_ps_F.parquet'); piv.to_parquet('/tmp/sfm_ps_piv.parquet')
