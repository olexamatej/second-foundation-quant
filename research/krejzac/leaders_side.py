"""Per team: implied daily side (sign of pnl*market dir) and how much it follows yesterday's market, by window."""
import json, numpy as np, pandas as pd
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
rows = []
for f in sorted((ROOT/'data/krejzac/days').glob('*.json')):
    d = json.loads(f.read_text())
    if not d.get('complete'): continue
    fb = d['benchmarks']['full_buy_eur']
    for t in d['teams']: rows.append(dict(day=d['day'], team=t['team_name'], pnl=t['pnl_eur'], mw=t.get('implied_avg_mw'), fb=fb))
T = pd.DataFrame(rows); T['day'] = pd.to_datetime(T.day)
P = T.pivot(index='day', columns='team', values='pnl'); FB = T.groupby('day').fb.first()
side = np.sign(P.mul(np.sign(FB), axis=0))               # +1 long-ish day (pnl has sign of full_buy)
yday = np.sign(FB.shift(1))
top = ['Els Quantre Fantàstics','Gaians','fritezovane opice','aLLMighty aLLMonds','2Good2BeTrue','gex','bahnaci.cz']
for a,b,lab in [('2026-03-05','2026-05-09','GOOD'),('2026-05-10','2026-06-07','NOW'),('2025-08-08','2025-09-02','AUG')]:
    m = (P.index>=a)&(P.index<=b)
    print(f"\n== {lab} {a}..{b}")
    for t in top:
        fol = (side.loc[m,t]*yday[m]).mean()
        print(f"  {t[:22]:22s} pnl {P.loc[m,t].sum()/1e3:6.0f}k  follows-yesterday {fol:+.2f}  right-side {(side.loc[m,t]>0).mean():.2f}")
