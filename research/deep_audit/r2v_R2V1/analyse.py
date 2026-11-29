"""Paired daily stats for /tmp/r2v_R2V1/hourly.csv. NW (Bartlett, lag floor(4(n/100)^(2/9))) t on daily Δ."""
import sys
import numpy as np, pandas as pd

R = pd.read_csv('/tmp/r2v_R2V1/hourly.csv')
R['day'] = pd.to_datetime(R.day)
BLK = [('Aug–Oct', '2025-07-31', '2025-10-31'), ('Nov–Jan', '2025-11-01', '2026-01-31'), ('Feb–Apr7', '2026-02-01', '2026-04-30')]


def nwt(x):
    x = np.asarray(x, float); n = len(x); mu = x.mean(); e = x - mu
    L = int(np.floor(4 * (n / 100) ** (2 / 9)))
    v = e @ e / n
    for l in range(1, L + 1): v += 2 * (1 - l / (L + 1)) * (e[l:] @ e[:-l]) / n
    return mu / np.sqrt(v / n)


def stats(dd):
    s = dd.sort_values(ascending=False)
    out = dict(mean=dd.mean(), t=nwt(dd), tot=dd.sum(), ex5=s.iloc[5:].sum(), win=(dd > 0).mean())
    for b, a, z in BLK:
        x = dd[(dd.index >= a) & (dd.index <= z)]
        out[b] = (x.sum(), nwt(x) if len(x) > 5 else np.nan)
    out['nblk+'] = sum(out[b][0] > 0 for b, _, _ in BLK)
    return out


day_spread = R.groupby('day').apply(lambda g: (g.real - g.da).mean())
longd = day_spread > 0
names = [c.split('|')[0] for c in R.columns if c.endswith('|60')]
rows = []
for cap in (60, 180):
    D = R.groupby('day')[[f'{n}|{cap}' for n in names]].sum()
    base = D[f'base|{cap}']
    for n in names:
        if n == 'base': continue
        dd = D[f'{n}|{cap}'] - base
        st = stats(dd); st.update(name=n, cap=cap, short=dd[~longd].sum(), long=dd[longd].sum()); rows.append(st)
    # oracle: tilt3 only on (ex-post) long days -- NOT gate-legal
    dd = (D[f'tilt3|{cap}'] - base).where(longd, 0.0)
    st = stats(dd); st.update(name='tilt3_ORACLElong', cap=cap, short=0.0, long=dd.sum()); rows.append(st)
    print(f'cap {cap}: base total {base.sum():,.0f}  days {len(base)}')
T = pd.DataFrame(rows)
pd.set_option('display.width', 250); pd.set_option('display.max_columns', 30)
fmt = lambda x: f'{x[0]/1e3:+.0f}k ({x[1]:+.2f})'
for b, _, _ in BLK: T[b] = T[b].map(fmt)
for c in ('tot', 'ex5', 'short', 'long'): T[c] = (T[c] / 1e3).round(0)
T['mean'] = T['mean'].round(0); T['t'] = T['t'].round(2); T['win'] = T['win'].round(2)
print(T[['cap', 'name', 'mean', 't', 'tot', 'ex5', 'win'] + [b for b, _, _ in BLK] + ['nblk+', 'short', 'long']].to_string(index=False))
print('long days', int(longd.sum()), 'of', len(longd))
print('cons coverage', R.cons.notna().mean().round(3), 'sstr coverage', R.sstr.notna().mean().round(3), 'disagree share', R.dis.mean().round(3), 'C6 active share', R.c6.mean().round(3))
for cap in (60, 180):
    print(cap, 'mean net', {n: round(R[f'{n}|{cap}|net'].mean(), 1) for n in ['base', 'cons50', 'tilt3', 'F20', 'C6c']})
T.to_csv('/tmp/r2v_R2V1/table.csv', index=False)
