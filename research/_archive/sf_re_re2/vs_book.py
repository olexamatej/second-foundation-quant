"""How much of the level overlay our book already carries: corr with our hist backtest (sf60_a5 OWN) and live daily pnl."""
import sys, json, warnings; warnings.filterwarnings('ignore')
from pathlib import Path
import numpy as np, pandas as pd
H = Path(__file__).parent; ROOT = H.parents[1]; sys.path.insert(0, str(H))
from detect import D, feats, pos_of, C
hb = pd.read_csv(ROOT / 'research/sf60_a5/out/hist_daily.csv', index_col=0, parse_dates=True)
own = hb['OWN_K0.0087']
live = {}
for f in ['/tmp/sfm/pnl.jsonl', str(ROOT / 'runs/live/pnl.jsonl')]:
    for l in open(f):
        j = json.loads(l); live[pd.Timestamp(j['day'])] = (j['pnl_eur'], j.get('strategy'))
lv = pd.DataFrame(live, index=['pnl', 'strat']).T; lv['pnl'] = lv.pnl.astype(float)
teams = json.load(open('/tmp/sfm/teams.json'))['daily']
cap = pd.Series({pd.Timestamp(x['day']): x['cap_mw'] for x in teams})
for name, thr_q in [('ewm5+m', 1.0), ('ewm7+m', 0.5), ('ewm3+m', 1.0), ('ewm14+m', 0.0), ('m_gate', 0.0)]:
    for s, book in [('hist', own), ('live', lv.pnl)]:
        d = D[D.src == s]; f = feats(d); sd = feats(D[D.src == 'hist'])[name].std()
        p = pos_of(f[name], thr_q * sd); ov = (C * 24 * p * d['mean']).rename('ov')
        j = pd.concat([ov, book.rename('book')], axis=1).dropna()
        if s == 'live': j = j[cap.reindex(j.index) == 60]  # 60 MW phase only
        # residual test: does overlay predict book shortfall? regress book on overlay
        b = np.polyfit(j.ov, j.book, 1)[0]
        print(f'{name:8s} q{thr_q} {s}: n={len(j)} corr(book,ov)={j.corr().iloc[0,1]:.2f} beta={b:.2f} ov_mean={j.ov.mean():.0f} book_mean={j.book.mean():.0f}')
# August 2025 timeline of the best detectors
d = D[D.src == 'live']; f = feats(d)
w = (d.index >= '2025-07-20') & (d.index <= '2025-09-05')
print(pd.concat([d['mean'].round(1), d.midday.round(1), f[['m_gate', 'ewm3', 'ewm5+m', 'ewm7+m', 'ewm14', 'cusum5', 'streak']].round(1)], axis=1)[w].to_string())
