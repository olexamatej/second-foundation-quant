"""A. How much of each team's PnL is a directional (full_buy) bet vs day-specific skill.
pnl_d = a + b*fb_d + c*|fb_d| + e.   b = constant long/short bias, c = timing skill (right side on big days).
Also implied day direction L_d = pnl_d / fb_d (fraction of full 24h cap, clipped) and its monthly mean."""
import numpy as np, pandas as pd, os
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
D = os.path.join(ROOT, 'data', 'lead180_trend')
t = pd.read_parquet(f'{D}/teams.parquet'); d = pd.read_parquet(f'{D}/days.parquet')
t = t.merge(d[['day', 'full_buy']], on='day')
t['m'] = t.day.str[:7]
def ols(y, X):
    X = np.column_stack([np.ones(len(y))] + X); b, *_ = np.linalg.lstsq(X, y, rcond=None)
    r = y - X @ b; s2 = r @ r / (len(y) - X.shape[1]); se = np.sqrt(np.diag(s2 * np.linalg.inv(X.T @ X)))
    return b, b / se, 1 - r @ r / ((y - y.mean()) @ (y - y.mean()))
LEAD3 = ['Mixstars', 'Shift Happens', 'Meow', 'qs595', 'Pastikari']
LEAD2 = ['Els Quantre Fantàstics', 'fritezovane opice', 'Gaians']
for era, cap, lo, hi in [('r2/60MW', 60, '2025-11-01', '2026-11-22'), ('r3/180MW', 180, '2026-11-23', '9999')]:
    print(f'\n===== {era} =====')
    e = t[(t.cap == cap) & (t.day >= lo) & (t.day <= hi)]
    tot = e.groupby('team').pnl.sum().sort_values(ascending=False)
    rows = []
    for team in tot.index:
        g = e[e.team == team].sort_values('day'); y = g.pnl.values; fb = g.full_buy.values
        b1, t1, r1 = ols(y, [fb])
        b2, t2, r2 = ols(y, [fb, np.abs(fb)])
        L = np.clip(y / np.where(np.abs(fb) > 5000 * cap / 180, fb, np.nan), -1, 1)
        rows.append(dict(team=team, n=len(y), total_k=y.sum() / 1e3, t_mean=y.mean() / y.std(ddof=1) * np.sqrt(len(y)),
                         beta_fb=b1[1], t_beta=t1[1], R2_fb=r1, bias_part_k=b1[1] * fb.sum() / 1e3,
                         b_const=b2[1], b_timing=b2[2], t_timing=t2[2], timing_part_k=b2[2] * np.abs(fb).sum() / 1e3,
                         alpha_k=b2[0] * len(y) / 1e3, Lmed=np.nanmedian(L), hit=np.mean(np.sign(y) == np.sign(fb))))
    R = pd.DataFrame(rows).set_index('team')
    pd.set_option('display.width', 250); pd.set_option('display.max_columns', 30)
    print(R.round(2).to_string())
    # monthly beta of leaders
    print('\nmonthly beta on full_buy (pnl ~ fb) and team month PnL k, mean fb k/d:')
    rows = []
    for m, gm in e.groupby('m'):
        r = dict(m=m, n=gm.day.nunique(), fb_mean_k=gm.drop_duplicates('day').full_buy.mean() / 1e3)
        for team in (LEAD3 + LEAD2 + ['bahnaci.cz']):
            g = gm[gm.team == team]
            if len(g) < 5: continue
            b, tt, _ = ols(g.pnl.values, [g.full_buy.values])
            r[team[:10] + '_b'] = round(b[1], 2); r[team[:10] + '_k'] = round(g.pnl.sum() / 1e3)
        rows.append(r)
    print(pd.DataFrame(rows).set_index('m').to_string())
