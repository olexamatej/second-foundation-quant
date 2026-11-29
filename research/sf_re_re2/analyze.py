"""Persistence, detectors, overlay test on data/regimes/regimes.parquet + hourly spreads."""
import sys, warnings; warnings.filterwarnings('ignore')
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(Path(__file__).parent))
import regimes as R
D = pd.read_parquet(ROOT / 'data/regimes/regimes.parquet')
pr = lambda *a: print(*a, flush=True)

def runs(x):
    x = x.dropna(); g = (x != x.shift()).cumsum(); r = x.groupby(g).agg(['first', 'size'])
    return r.groupby('first')['size'].agg(['count', 'mean', 'median', 'max'])

pr('## regime composition'); 
for col in ['day_type', 'trend_dir', 'midday_sign', 'driver', 'level', 'season', 'weekend']:
    t = D.groupby(['src', col])['mean'].agg(['size', 'mean']).round(2); pr(t.unstack(0).to_string())
pr('## persistence: daily mean autocorr lag1/2/7')
for s, d in D.groupby('src'):
    m = d['mean']; pr(s, [round(m.autocorr(k), 3) for k in (1, 2, 3, 7)], 'midday', [round(d.midday.autocorr(k), 3) for k in (1, 2, 7)])
pr('## run lengths (days)')
for s, d in D.groupby('src'):
    for col in ['trend_dir', 'midday_sign', 'level']:
        pr(s, col); pr(runs(d[col]).round(2).to_string())
pr('## transition matrix trend_dir (row=today, col=tomorrow)')
for s, d in D.groupby('src'):
    pr(s); pr(pd.crosstab(d.trend_dir, d.trend_dir.shift(-1), normalize='index').round(2).to_string())
pr('## monthly mean spread (live) and midday')
pr(D[D.src == 'live'].groupby(D[D.src == 'live'].index.to_period('M'))[['mean', 'midday', 'morning', 'evening', 'night']].mean().round(1).to_string())
pr(D[D.src == 'hist'].groupby(D[D.src == 'hist'].index.to_period('M'))[['mean', 'midday']].mean().round(1).T.to_string())

# ---------- gate-legal predictability ----------
pr('## predictability of day sign / midday sign / trend_dir from gate features')
for s, d in D.groupby('src'):
    for f in ['m_gate', 'x_gate']:
        ok = d[f].notna() & d['mean'].notna()
        dd = d[ok]
        pr(s, f, 'n', ok.sum(), 'day sign hit', round((np.sign(dd[f]) == np.sign(dd['mean'])).mean(), 3),
           'midday hit', round((np.sign(dd[f]) == dd.midday_sign).mean(), 3),
           'corr mean', round(dd[f].corr(dd['mean']), 3), 'corr midday', round(dd[f].corr(dd.midday), 3),
           'trend-day dir hit', round((np.sign(dd[f]) == np.sign(dd['mean']))[dd.day_type == 'trend'].mean(), 3),
           'P(trend)|top-tercile |f|', round((dd.day_type == 'trend')[dd[f].abs() > dd[f].abs().quantile(2 / 3)].mean(), 3), 'base', round((dd.day_type == 'trend').mean(), 3))
