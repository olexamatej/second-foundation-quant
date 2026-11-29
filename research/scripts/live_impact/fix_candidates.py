import numpy as np, pandas as pd, warnings; warnings.filterwarnings('ignore')
pd.set_option('display.width',300); pd.set_option('display.max_columns',40)
K, KS = 0.028, 0.0195
t = pd.read_pickle('research/live_impact/out/crowd_table.pkl')
t['d'] = pd.to_datetime(t.d); t = t.sort_values('t').reset_index(drop=True)
t = t[t.d >= '2025-03-15'].copy()
t['cap'] = np.where(t.d < '2025-07-31', 20.0, 60.0)
t['q'] = np.clip(t.s_hat / (2*KS), -t.cap, t.cap)
t['pre'] = t.S + K*t.own.fillna(0)            # spread before our own impact
t['blk'] = pd.cut(t.hr, [-1,5,11,17,23], labels=['00-05','06-11','12-17','18-23'])
P = lambda q: q*(t.pre - K*q)
t['p_full'] = P(t.q)
# --- lagged info available at the gate of day D
g = t.set_index(['d','hr'])
lag = lambda col, n: t.apply(lambda r: np.nan, axis=1) if False else pd.Series(
    g[col].reindex(pd.MultiIndex.from_arrays([t.d - pd.Timedelta(days=n), t.hr])).values, index=t.index)
t['oth1'] = lag('others', 1); t['oth2'] = lag('others', 2)
t['flow1'] = lag('flow', 1)
# D-1 morning mean spread (hours 00-11 known at gate)
m = t[t.hr < 12].groupby('d').S.mean(); t['m1'] = (t.d - pd.Timedelta(days=1)).map(m)
books = {'full': t.q}
agree = np.sign(t.q) == np.sign(t.oth1)
books['A drop disagree(oth1)'] = t.q.where(agree | t.oth1.isna(), 0)
books['A flip disagree(oth1)'] = t.q.where(agree | t.oth1.isna(), -t.q)
books['B crowd sign oth1'] = (np.sign(t.oth1) * t.cap).fillna(t.q)
big = t.oth1.abs() > 400
books['A2 flip disagree if |oth1|>400'] = t.q.where(agree | t.oth1.isna() | ~big, -t.q)
books['C no buys if m1<0'] = t.q.where(~((t.m1 < 0) & (t.q > 0)), 0)
books['C half buys if m1<0'] = t.q.where(~((t.m1 < 0) & (t.q > 0)), t.q/2)
books['C2 no sells if m1>0'] = t.q.where(~((t.m1 > 0) & (t.q < 0)), 0)
books['C3 both'] = books['C no buys if m1<0'].where(~((t.m1 > 0) & (t.q < 0)), 0)
# --- trailing per-block gate on own proxy PnL (known: D-1 for hr<12, D-2 for hr>=12)
bp = t.groupby(['d','blk'], observed=True).p_full.sum().unstack()
for k in (3, 5, 7, 10, 14):
    roll = {}
    for b in bp.columns:
        sh = 1 if b in ('00-05','06-11') else 2
        roll[b] = bp[b].shift(sh).rolling(k, min_periods=k).sum()
    roll = pd.DataFrame(roll)
    gate = pd.Series([roll[b].get(d, np.nan) for d, b in zip(t.d, t.blk)], index=t.index)
    books[f'E gate blk k={k}'] = t.q.where(~(gate < 0), 0)
    books[f'E flip blk k={k}'] = t.q.where(~(gate < 0), -t.q)
    if k in (7,):
        books[f'E gate night only k={k}'] = t.q.where(~((gate < 0) & (t.hr < 6)), 0)
t = t.dropna(subset=['S','s_hat'])
per = [('03-15..07-30 (20MW)','2025-03-15','2025-07-30'),('07-31..09-15','2025-07-31','2025-09-15'),('09-16..11-08','2025-09-16','2025-11-08'),
       ('11-09..11-30','2025-11-09','2025-11-30'),('12-01..12-22','2025-12-01','2025-12-22'),('12-23..01-15','2025-12-23','2026-01-16'),
       ('ALL 60MW','2025-07-31','2026-01-16')]
rows = []
for name, q in books.items():
    q = q.reindex(t.index); p = q*(t.pre - K*q)
    day = p.groupby(t.d).sum(); base = t.p_full.groupby(t.d).sum()
    r = {'book': name}
    for lab, a, b in per:
        x = day[a:b]; r[lab] = x.mean()
    x = (day - base)['2025-07-31':]
    r['t_vs_full'] = x.mean()/x.std(ddof=1)*np.sqrt(len(x)) if x.std() > 0 else 0
    x2 = (day - base)[:'2025-07-30']; r['t20'] = x2.mean()/x2.std(ddof=1)*np.sqrt(len(x2)) if x2.std() > 0 else 0
    r['n_per_pos'] = sum(((day - base)[a:b].mean() > 0) for lab, a, b in per[:-1])
    rows.append(r)
print(pd.DataFrame(rows).set_index('book').round(0).assign(t_vs_full=lambda d: pd.DataFrame(rows).set_index('book').t_vs_full.round(2), t20=lambda d: pd.DataFrame(rows).set_index('book').t20.round(2)).to_string())
act = (t.own*t.S).groupby(t.d).sum()
print('\nactual own*S per day by period:', {lab: round(act[a:b].mean()) for lab, a, b in per})
print('days', {lab: t.d[(t.d>=a)&(t.d<=b)].nunique() for lab,a,b in per})
