"""Lean rule with |fb| control; implied daily lean; turn lags; phase steps."""
import numpy as np, pandas as pd
df = pd.read_csv('research/sf_re_re3/daily_lean.csv', index_col=0, parse_dates=True)
names = ['aLLMighty aLLMonds', 'gex', 'Els Quantre Fantàstics', 'fritezovane opice', '2Good2BeTrue', 'US']
df['L5_n'] = df[[c + '_n' for c in names[:5]]].mean(axis=1)
def fit(y, cols):
    m = y.notna()
    for c in cols: m &= c.notna()
    A = np.c_[[c[m] for c in cols]].T; A = np.c_[A, np.ones(m.sum())]
    b = np.linalg.lstsq(A, y[m], rcond=None)[0]; e = y[m] - A @ b
    se = np.sqrt(np.diag(e.var() * len(e) / (len(e) - A.shape[1]) * np.linalg.inv(A.T @ A)))
    return b, b / se, int(m.sum())
print('== pnl_n ~ fb + |fb| + fb*sign(EWMA past fb, lag2) ; t(interaction) ==')
rows = []
for era, msk in [('20MW', df.cap < 40), ('60MW', df.cap >= 40)]:
    d = df[msk]
    for hl in (1, 3, 7, 14, 20, 30, 45, 60):
        for lag in (1, 2):
            x = df.fb_n.shift(lag).ewm(halflife=hl, min_periods=3).mean()[msk]
            for tg in ['L5', 'aLLMighty aLLMonds', 'gex', 'US']:
                b, t, n = fit(d[tg + '_n'], [d.fb_n, d.fb_n.abs(), d.fb_n * np.sign(x)])
                rows.append(dict(era=era, hl=hl, lag=lag, tg=tg, n=n, b_fb=b[0], t_abs=t[1], b_int=b[2], t_int=t[2]))
R = pd.DataFrame(rows)
for era in ('20MW', '60MW'):
    print(era, 'lag2'); print(R[(R.era == era) & (R.lag == 2)].pivot_table(index='tg', columns='hl', values='t_int').round(2).to_string())
    print(era, 'lag1 (NOT gate-legal: D-1 full day)'); print(R[(R.era == era) & (R.lag == 1)].pivot_table(index='tg', columns='hl', values='t_int').round(2).to_string())
print('\n== base: b_fb (lean) and t of |fb| (trend skill), no interaction ==')
for era, msk in [('20MW', df.cap < 40), ('60MW', df.cap >= 40)]:
    d = df[msk]
    for tg in names + ['L5']:
        b, t, n = fit(d[tg + '_n'], [d.fb_n, d.fb_n.abs()])
        print(f'{era} {tg:24s} n={n} lean b_fb={b[0]:+.3f} (t {t[0]:+.1f})  |fb| b={b[1]:+.3f} (t {t[1]:+.1f})')
# 20-day rolling lean (b_fb with |fb| control) -> turn detection
def rlean(y, w=20):
    out = pd.Series(np.nan, index=df.index)
    for i in range(w - 1, len(df)):
        s = slice(i - w + 1, i + 1)
        yy = y.iloc[s]; m = yy.notna()
        if m.sum() < 14: continue
        A = np.c_[df.fb_n.iloc[s][m], df.fb_n.iloc[s][m].abs(), np.ones(m.sum())]
        out.iloc[i] = np.linalg.lstsq(A, yy[m], rcond=None)[0][0]
    return out
print('\n== rolling lean (10d window, b_fb with |fb| ctrl) and market level EWMA; sign turns ==')
lv = df.fb_n.rolling(20).mean()  # centred-free trailing market level
turns_m = lv.index[(np.sign(lv) != np.sign(lv.shift(1))) & lv.notna() & lv.shift(1).notna()]
print('market 20d level sign turns:', [str(t.date()) for t in turns_m])
for w in (10, 20):
    for tg in ['aLLMighty aLLMonds', 'gex', 'L5', 'US']:
        r = rlean(df[tg + '_n'], w)
        df[f'lean{w}_{tg}'] = r
        tt = r.index[(np.sign(r) != np.sign(r.shift(1))) & r.notna() & r.shift(1).notna()]
        lags = []
        for t in turns_m:
            nxt = [u for u in tt if u >= t - pd.Timedelta(days=30) and np.sign(r.loc[u]) == np.sign(lv.loc[t])]
            if nxt: lags.append(min(nxt, key=lambda u: abs((u - t).days)) - t)
        print(f'w{w} {tg:20s} lean turns={len(tt)}  lag to nearest same-direction turn (d) vs market turns:', [l.days for l in lags])
print('\n== monthly: corr(lean20_L5, level20) and lean at phase boundary ==')
print('corr lean20 vs lv20 (same day):', {tg: round(df[f'lean20_{tg}'].corr(lv), 2) for tg in ['L5', 'aLLMighty aLLMonds', 'gex', 'US']})
for k in range(-10, 21, 5):
    print(f'corr lean20_L5 vs lv20 shifted {k:+d}d:', round(df['lean20_L5'].corr(lv.shift(k)), 3))
# phase step: lean10 around 07-31, and around round boundaries
rb = []
pass
for b in list(rb) + [pd.Timestamp('2025-07-31')]:
    pre = df.loc[b - pd.Timedelta(days=10):b - pd.Timedelta(days=1)]
    post = df.loc[b:b + pd.Timedelta(days=9)]
    def lean_w(d, tg):
        bb, t, n = fit(d[tg + '_n'], [d.fb_n, d.fb_n.abs()]); return bb[0]
    print(str(b.date()), 'pre/post 10d lean:', {tg[:6]: (round(lean_w(pre, tg), 2), round(lean_w(post, tg), 2)) for tg in ['L5', 'aLLMighty aLLMonds', 'gex', 'US']},
          'mkt fb_n pre/post', round(pre.fb_n.mean()), round(post.fb_n.mean()))
df.to_csv('research/sf_re_re3/daily_lean2.csv')
R.to_csv('research/sf_re_re3/rule_grid_ctrl.csv', index=False)
