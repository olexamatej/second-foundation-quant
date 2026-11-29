"""Gate-legal level detectors -> overlay PnL (frictionless, C*pos*sum spread over block), detection lag / false alarms."""
import sys, warnings; warnings.filterwarnings('ignore')
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]
D = pd.read_parquet(ROOT / 'data/regimes/regimes.parquet')
C = 60.0; pr = lambda *a: print(*a, flush=True)
COL = {'all': 'mean', 'midday': 'midday', 'morning': 'morning', 'evening': 'evening', 'night': 'night'}
HRS = {'all': 24, 'midday': 6, 'morning': 5, 'evening': 7, 'night': 6}

def feats(d):
    """Signals for day D using only full days <= D-2 and D-1 00..10 (m_gate)."""
    m2 = d['mean'].shift(2)  # D-2 full-day mean
    f = pd.DataFrame(index=d.index)
    for hl in (1, 2, 3, 5, 7, 10, 14, 20, 30):
        e = m2.ewm(halflife=hl, min_periods=1).mean()
        f[f'ewm{hl}'] = e
        f[f'ewm{hl}+m'] = (e + d.m_gate.fillna(0) * 0.5) / 1.5  # blend partial D-1 morning
    for hl in (3, 7, 14):
        f[f'ewmMid{hl}'] = d.midday.shift(2).ewm(halflife=hl, min_periods=1).mean()
    f['m_gate'] = d.m_gate; f['x_gate'] = d.x_gate
    # sign streak of daily means (D-2 backwards) incl. D-1 morning sign
    sg = np.sign(m2); st = sg.groupby((sg != sg.shift()).cumsum()).cumcount() + 1
    f['streak'] = sg * st
    # CUSUM on D-2 daily means, k = slack, reset at 0
    for k in (5, 10):
        sp, sn, out = 0., 0., []
        for v in m2.values:
            if np.isnan(v): out.append(0); continue
            sp = max(0, sp + v - k); sn = max(0, sn - v - k); out.append(sp - sn)
        f[f'cusum{k}'] = out
    return f

def pos_of(sig, thr, mode='sign'):
    p = np.where(sig > thr, 1, np.where(sig < -thr, -1, 0)); return pd.Series(p, sig.index)

def tstat(x):
    x = x.dropna(); return x.mean() / (x.std(ddof=1) / np.sqrt(len(x))) if len(x) > 2 else np.nan

def evalo(d, pos, block):
    pnl = C * HRS[block] * pos * d[COL[block]]
    x = pnl.dropna(); top = x.sort_values(ascending=False)
    return dict(n=len(x), mean=x.mean(), t=tstat(x), ex5=top.iloc[5:].mean(), active=(pos != 0).mean())

if __name__ == '__main__':
    rows = []
    FE = {s: (d, feats(d)) for s, d in D.groupby('src')}
    for block in ['all', 'midday', 'morning', 'evening', 'night']:
        for sname in FE['hist'][1].columns:
            sd_ = FE['hist'][1][sname].std()
            for q in (0, 0.25, 0.5, 1.0):
                thr = q * sd_ if not sname.startswith('streak') else [0, 1, 2, 3][[0, .25, .5, 1].index(q)]
                r = {'block': block, 'sig': sname, 'thr_q': q}
                for s in ('hist', 'live'):
                    d, f = FE[s]; p = pos_of(f[sname], thr)
                    e = evalo(d, p, block); r.update({f'{s}_{k}': v for k, v in e.items()})
                    if s == 'live':
                        a = (d.index >= '2025-07-31') & (d.index <= '2025-08-28')
                        r['aug_k'] = (C * HRS[block] * p * d[COL[block]])[a].mean() / 1e3
                        r['aug_longshare'] = (p[a] > 0).mean()
                        r['live_pre731'] = (C * HRS[block] * p * d[COL[block]])[d.index < '2025-07-31'].mean()
                rows.append(r)
    T = pd.DataFrame(rows)
    T.to_csv(Path(__file__).parent / 'detectors.csv', index=False)
    cols = ['block', 'sig', 'thr_q', 'hist_mean', 'hist_t', 'hist_ex5', 'live_mean', 'live_t', 'live_ex5', 'live_pre731', 'aug_k', 'aug_longshare', 'hist_active']
    pr('## top by hist_t'); pr(T.sort_values('hist_t', ascending=False)[cols].head(25).round(2).to_string(index=False))
    pr('## PASS-ish: hist_t>=2 & live_mean>0 & ex5>0'); P = T[(T.hist_t >= 2) & (T.live_mean > 0) & (T.hist_ex5 > 0) & (T.live_ex5 > 0)]
    pr(P.sort_values('hist_t', ascending=False)[cols].round(2).to_string(index=False))
    pr('## best Aug catchers with hist_t>0'); pr(T[T.hist_t > 0].sort_values('aug_k', ascending=False)[cols].head(15).round(2).to_string(index=False))

