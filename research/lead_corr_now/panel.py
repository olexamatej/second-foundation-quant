"""Merge every leaderboard snapshot we have (full polls + live top5 log + our pnl) into one cumulative panel by as_of day."""
import json, numpy as np, pandas as pd
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
P={}
def add(asof,teams):
    k=pd.Timestamp(asof).normalize().tz_localize(None); P.setdefault(k,{}).update(teams)
for v in json.load(open(ROOT/'data/lead_corr_now/lb.json')).values(): add(v['as_of'],v['teams'])
for f in ['data/sf_leaders_q1/snaps.jsonl','data/leaderboard_snaps/snaps.jsonl']:
    for l in open(ROOT/f): r=json.loads(l); add(r['as_of_simulated_at'],r['teams'])
for l in open(ROOT/'runs/live/leaderboard.jsonl'):
    r=json.loads(l); t={n:p for _,n,p in r['top5']}; t['bahnaci.cz']=r['pnl_eur']; add(r['as_of'],t)
cum=pd.DataFrame(P).T.sort_index()
cum.to_csv(ROOT/'research/lead_corr_now/out_cum.csv')
if __name__=='__main__':
    US='bahnaci.cz'
    last=cum.iloc[-1].dropna().sort_values(ascending=False); print(cum.index[-1].date()); print((last/1e3).round(0).head(9).to_string())
    top=['Els Quantre Fantàstics','Gaians','fritezovane opice','aLLMighty aLLMonds','2Good2BeTrue','gex',US]
    for a,b in [('2025-12-01','2026-01-26'),('2026-01-26','2026-03-05'),('2026-02-14','2026-03-23'),('2026-03-05','2026-04-30'),('2026-03-23','2026-05-03'),('2026-04-11','2026-05-03')]:
        A=cum.loc[:a].ffill().iloc[-1]; B=cum.loc[:b].ffill().iloc[-1]
        n=(pd.Timestamp(b)-pd.Timestamp(a)).days
        print(f'{a}->{b} ({n}d) kEUR/d:', {t[:10]:round((B[t]-A[t])/n/1e3,1) for t in top})
