"""Leaders' directional lean vs market level (teams.json, 302 d). Usage: .venv/bin/python -I research/sf_re_re3/lean.py"""
import json, numpy as np, pandas as pd
D = json.load(open('/tmp/sfm/teams.json'))
T = {t['team_id']: t['team_name'] for t in D['teams']}
top = [t['team_id'] for t in sorted(D['teams'], key=lambda t: -t['overall_pnl_eur'])[:6]]
us = [t['team_id'] for t in D['teams'] if t['is_us']][0]
rows = []
for d in D['daily']:
    p = d.get('published_pnl_eur') or {}
    if not isinstance(p, dict): continue
    r = dict(day=d['day'], fb=d['full_buy_eur'], hb=d['hourly_bias_eur'], cap=d['cap_mw'], rnd=d['round_number'])
    for t in top + [us]: r[T[t] if t != us else 'US'] = p.get(t, np.nan)
    rows.append(r)
df = pd.DataFrame(rows).set_index('day'); df.index = pd.to_datetime(df.index)
names = [T[t] for t in top if t != us] + ['US']
print('days', len(df), 'caps', df.cap.value_counts().to_dict(), 'rounds', df.rnd.unique())
print('teams', names)
# normalise to per-MW-cap: fb and pnl scale with cap
for c in names + ['fb', 'hb']: df[c + '_n'] = df[c] / df.cap
# 1) rolling betas (pnl ~ fb + hb), windows 5/10/20
def rbeta(y, X, w):
    out = []
    for i in range(len(y)):
        if i < w - 1: out.append([np.nan] * X.shape[1]); continue
        yy, XX = y[i-w+1:i+1], X[i-w+1:i+1]
        m = np.isfinite(yy)
        if m.sum() < w * 0.7: out.append([np.nan]*X.shape[1]); continue
        A = np.c_[XX[m], np.ones(m.sum())]
        out.append(np.linalg.lstsq(A, yy[m], rcond=None)[0][:X.shape[1]])
    return np.array(out)
X = df[['fb_n', 'hb_n']].to_numpy()
B = {}
for w in (5, 10, 20):
    for c in names:
        b = rbeta(df[c + '_n'].to_numpy(), X, w)
        df[f'bfb{w}_{c}'] = b[:, 0]; df[f'bhb{w}_{c}'] = b[:, 1]
print('\n== rolling 20d beta to full_buy by month (median), per team ==')
mon = df.index.to_period('M')
print(pd.DataFrame({c: df[f'bfb20_{c}'].groupby(mon).median() for c in names}).round(2).to_string())
print('\n== rolling 20d beta to hourly_bias by month (median) ==')
print(pd.DataFrame({c: df[f'bhb20_{c}'].groupby(mon).median() for c in names}).round(2).to_string())
print('\n== market level by month: mean full_buy/cap (EUR/MW/day), hb/cap ==')
print(pd.DataFrame({'fb_n': df.fb_n.groupby(mon).mean(), 'fb_pos%': (df.fb > 0).groupby(mon).mean()*100,
                    'hb_n': df.hb_n.groupby(mon).mean()}).round(1).to_string())
# 2) lean inference: pnl_n = a*fb_n + c*fb_n*sig(x) ; x = EWMA of past fb_n (days <= D-2, gate-legal: D-1 full day not known at gate)
#    also with D-1 (not gate legal, info only)
def ewma_past(s, hl, lag):
    v = s.shift(lag)
    return v.ewm(halflife=hl, min_periods=3).mean()
print('\n== rule inference: pnl_n ~ fb_n + fb_n*sign(EWMA_hl(fb_n, lag)) ; t of interaction (pooled top5 avg pnl) ==')
lead = [c for c in names if c != 'US'][:5]
df['L5_n'] = df[[c + '_n' for c in lead]].mean(axis=1)
res = []
for era, msk in [('all', df.cap > 0), ('20MW', df.cap < 40), ('60MW', df.cap >= 40)]:
    for lag in (1, 2):
        for hl in (1, 2, 3, 5, 7, 10, 14, 20, 30, 45, 60):
            x = ewma_past(df.fb_n, hl, lag)
            for kind in ('sign', 'lin'):
                z = np.sign(x) if kind == 'sign' else x / x.std()
                for tgt in lead[:2] + ['L5', 'US']:
                    y = df[tgt + '_n']
                    m = msk & y.notna() & z.notna()
                    A = np.c_[df.fb_n[m], df.fb_n[m] * z[m], np.ones(m.sum())]
                    b, r, *_ = np.linalg.lstsq(A, y[m], rcond=None)
                    e = y[m] - A @ b; s2 = e.var() * len(e) / (len(e) - 3)
                    se = np.sqrt(np.diag(s2 * np.linalg.inv(A.T @ A)))
                    res.append(dict(era=era, lag=lag, hl=hl, kind=kind, tgt=tgt, n=int(m.sum()), b_fb=b[0], b_int=b[1], t_int=b[1]/se[1]))
R = pd.DataFrame(res)
for era in ('all', '20MW', '60MW'):
    q = R[(R.era == era) & (R.tgt == 'L5')].pivot_table(index=['lag', 'hl'], columns='kind', values='t_int')
    print(f'-- {era} (L5 top-5 mean; t of fb*signal interaction; >0 = leaders lean WITH past level) --')
    print(q.round(2).T.to_string())
print('\n-- per team, lag2, sign, t_int by hl --')
for era in ('20MW', '60MW'):
    q = R[(R.era == era) & (R.lag == 2) & (R.kind == 'sign')].pivot_table(index='tgt', columns='hl', values='t_int')
    print(era); print(q.round(2).to_string())
R.to_csv('research/sf_re_re3/rule_grid.csv', index=False)
df.to_csv('research/sf_re_re3/daily_lean.csv')
