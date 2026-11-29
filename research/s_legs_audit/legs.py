"""Summer readiness audit: per-leg PnL of the live book by season (linear-impact proxy, Euler impact split).
Legs re-simulated on history: S_hat beta 0.025 (v2rb_shat.jsonl, pre-tilt), shape14x2, day jump 80·z·w, night jump 40·z.
'rest' = actual logged net − reconstructed legs (rhatu MM / thermal / holiday / ladder execution as actually traded),
only where the logged book is the current one is that meaningful; reported for completeness.
Leg PnL_i = Σ q_i·(y − K·Q), Q = clipped total, so legs sum to Q·y − K·Q².
Usage: .venv/bin/python -I research/s_legs_audit/legs.py
"""
import json, sys
import numpy as np, pandas as pd

R = '/home/dev/projects/personal/second-foundation-quant'
fs = ['/tmp/sfk/full_r2.csv', '/tmp/sfk/full_r3.csv', '/tmp/sfk/r3_tail.csv']
cols = ['delivery_utc', 'market.spread_eur_mwh', 'forecasts.wind.forecasters_mw', 'team.net_energy_mwh']
df = pd.concat([pd.read_csv(f, usecols=cols) for f in fs], ignore_index=True)
df['t'] = pd.to_datetime(df.delivery_utc, utc=True)
df = df.drop_duplicates('t', keep='last').sort_values('t').reset_index(drop=True)
df['day'] = df.t.dt.strftime('%Y-%m-%d'); df['h'] = df.t.dt.hour; df['y'] = df['market.spread_eur_mwh']
W = np.array([json.loads(x) if isinstance(x, str) else [np.nan] * 4 for x in df['forecasts.wind.forecasters_mw']], float)
df['wm'] = W.mean(1); df['qa'] = df['team.net_energy_mwh'].fillna(0.0)
S = {}
for l in open(f'{R}/runs/live/v2rb_shat.jsonl'):
    r = json.loads(l); S[r['delivery_utc'][:13]] = r['s_hat']
df['s'] = [S.get(t.strftime('%Y-%m-%dT%H')) for t in df.t]; df['s'] = df.s.astype(float)
df = df[df.y.notna()].copy()
# jump J(D) = mean forecast(D,00) - mean forecast(D-1,23)
w0 = df[df.h == 0].set_index('day').wm
w23 = df[df.h == 23].copy(); w23['nd'] = (w23.t + pd.Timedelta(hours=1)).dt.strftime('%Y-%m-%d'); w23 = w23.set_index('nd').wm
J = (w0 - w23).dropna()
z_live = (J - 300) / 2300
sd60 = J.rolling(60, min_periods=30).std().shift(1).clip(lower=1000)
z_ad = ((J - 300) / sd60).fillna(z_live)
# shape: mean over N days ending D-2 of (y - day mean) per hour
df['rel'] = df.y - df.groupby('day').y.transform('mean')
P = df.pivot_table(index='day', columns='h', values='rel')
def shape(N):
    return P.shift(2).rolling(N, min_periods=max(5, N // 2)).mean()
def lookup(M):
    return np.nan_to_num(np.array([M.at[d, h] if d in M.index and h in M.columns else np.nan for d, h in zip(df.day, df.h)]))
sh14, sh7 = lookup(shape(14)), lookup(shape(7))
mo = df.t.dt.month.values; h = df.h.values; night = h < 6
w = np.where(h < 12, 1.0, np.where(h < 18, 0.5, 0.0))
zl = np.nan_to_num(df.day.map(z_live).values.astype(float)); za = np.nan_to_num(df.day.map(z_ad).values.astype(float))
cap = np.where(df.day >= '2026-11-23', 180.0, 60.0)
s = np.nan_to_num(df.s.values)

def legs(shp=sh14, z=zl):
    return {'shat': np.where(night, 0, 0.025 * s / 0.039), 'shape': np.where(night, 0, 2.0 * shp),
            'jump_day': np.where(night, 0, 80 * z * w), 'jump_night': np.where(night, 40 * z, 0)}

def pnl_legs(L, K, with_rest=False):
    Q = sum(L.values())
    if with_rest:
        L = dict(L, rest=df.qa.values - Q); Q = df.qa.values
    Qc = np.clip(Q, -cap, cap); f = np.where(np.abs(Q) > 1e-9, Qc / np.where(Q == 0, 1, Q), 0)
    out = {k: pd.Series(v * f * (df.y.values - K * Qc)).groupby(df.day.values).sum() for k, v in L.items()}
    return pd.DataFrame(out)

def season(d):
    m = int(d[5:7]); y = d[:4]
    if d >= '2028-03': return 'spring28'
    if 4 <= m <= 9: return f'summer{y}'
    return f'winter{int(y) - (1 if m <= 3 else 0)}/{(int(y) - (1 if m <= 3 else 0)) % 100 + 1}'

def stat(x):
    x = x.dropna(); n = len(x)
    if n < 3: return '   n/a'
    t = x.mean() / (x.std() / np.sqrt(n)) if x.std() > 0 else 0
    return f'{x.mean() / 1e3:+6.2f}k(t{t:+4.1f})'

if __name__ == '__main__':
    print('days', df.day.min(), df.day.max(), 'S_hat coverage', round(df.s.notna().mean(), 3))
    for K in (0.0195, 0.03):
        D = pnl_legs(legs(), K)
        D['season'] = [season(d) for d in D.index]
        print(f'\n=== K={K}: leg PnL €/day by season (re-simulated legs, clipped to era cap)')
        g = D.groupby('season')
        print(f'{"season":14s} {"n":>4s} ' + ' '.join(f'{c:>16s}' for c in D.columns[:-1]))
        for k, x in g:
            print(f'{k:14s} {len(x):4d} ' + ' '.join(f'{stat(x[c]):>16s}' for c in D.columns[:-1]))
    # wind jump diagnostics by season
    jd = pd.DataFrame({'J': J, 'z': z_live}); jd['season'] = [season(d) for d in jd.index]
    print('\nJump |z| and sd(J) by season'); print(jd.groupby('season').agg(absz=('z', lambda v: v.abs().mean()), sdJ=('J', 'std'), n=('J', 'size')).round(3))
