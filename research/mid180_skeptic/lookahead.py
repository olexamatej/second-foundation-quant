"""(2) Look-ahead audit: the live hour_shape (bot/strategy.py, imported read-only) vs our row-based trail(DV,14,lag2),
and a perturbation test (scramble spreads of D-1 and D, the shape for D must not move)."""
import sys, os, numpy as np, pandas as pd
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..')); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import H, DV, days, trail
try:
    from bot.strategy import hour_shape
except Exception as e:
    print('import failed', e); sys.exit()
sp = pd.DataFrame({'delivery_utc': pd.to_datetime(H.day) + pd.to_timedelta(H.h, 'h'), 'spread': H.spread})
sp['delivery_utc'] = sp.delivery_utc.dt.tz_localize('UTC')
T = trail(DV, 14)
rng = np.random.default_rng(0); worst = 0; worst_pert = 0; n = 0
r3 = [d for d in days if d >= '2026-12-10']
for d in rng.choice(r3, 25, replace=False):
    a = hour_shape(sp, d, 14); b = T.loc[d]
    worst = max(worst, max(abs(a[h] - b[h]) for h in range(24)))
    p = sp.copy(); m = p.delivery_utc >= pd.Timestamp(d, tz='UTC') - pd.Timedelta(days=1)
    p.loc[m, 'spread'] = rng.normal(0, 500, m.sum())
    c = hour_shape(p, d, 14); worst_pert = max(worst_pert, max(abs(a[h] - c[h]) for h in range(24))); n += 1
print(f'{n} r3 days: max |bot hour_shape - trail(DV,14,lag2)| = {worst:.2e}; after scrambling D-1 and D spreads: {worst_pert:.2e}')
