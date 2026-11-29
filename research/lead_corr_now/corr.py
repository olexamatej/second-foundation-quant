import json, numpy as np, pandas as pd
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
US='bahnaci.cz'
P={}
for f in ['data/sf_leaders_q1/snaps.jsonl','data/leaderboard_snaps/snaps.jsonl']:
    for l in open(ROOT/f): r=json.loads(l); P[pd.Timestamp(r['as_of_simulated_at']).normalize().tz_localize(None)]=r['teams']
for v in json.load(open(ROOT/'data/lead_corr_now/lb.json')).values(): P[pd.Timestamp(v['as_of']).normalize().tz_localize(None)]=v['teams']
cum=pd.DataFrame(P).T.sort_index()
gap=cum.index.to_series().diff().dt.days
daily=cum.diff()[gap==1]
print('daily obs:', len(daily), daily.index.min().date(), daily.index.max().date())
top=['Els Quantre Fantàstics','Gaians','fritezovane opice','aLLMighty aLLMonds','2Good2BeTrue','gex','nahé op(i)ce','Pastikari','Mixstars']
C=daily[[US]+top].corr()
print('corr with us:'); print(C.loc[US].round(2).to_string())
lead=daily[top[:5]].mean(axis=1); field=daily.drop(columns=[US]).mean(axis=1)
print('corr us vs top5 avg', round(daily[US].corr(lead),2), ' vs field avg', round(daily[US].corr(field),2))
b=np.polyfit(field, daily[US],1); print('beta to field', b.round(2))
print('field corr matrix top5 avg pairwise', round(C.loc[top[:5],top[:5]].values[np.triu_indices(5,1)].mean(),2))
print((daily[[US]+top[:5]]/1e3).round(1).assign(field=(field/1e3).round(1)).to_string())
print()
for name,m in [('pre Mar5',daily.index<'2026-03-05'),('Mar5+',daily.index>='2026-03-05')]:
    x=daily[m]; f=field[m]; l=lead[m]
    up,dn=f>0,f<=0
    print(name,'n',m.sum(),'corr top5',round(x[US].corr(l),2),'beta field',round(np.polyfit(f,x[US],1)[0],2),
          '| field-up days: us',round(x[US][up].mean()/1e3,1),'top5',round(l[up].mean()/1e3,1),
          '| field-down days: us',round(x[US][dn].mean()/1e3,1),'top5',round(l[dn].mean()/1e3,1))
