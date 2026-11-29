import pandas as pd, numpy as np, re
from scipy import stats
out=open('runs/live/bot.out').read().splitlines()
err={}
for l in out:
    m=re.search(r'day=(\d{4}-\d\d-\d\d) .*?s (.*)',l)
    if m: err[m.group(1)]=('nofeed' if 'without feeds' in l else 'nodata' if 'data: Game API' in l else 'ok')
a=pd.read_csv('/tmp/sfk/r3_live.csv',usecols=['delivery_utc','team.pnl_eur','team.net_energy_mwh','market.spread_eur_mwh'])
b=pd.read_csv('/tmp/sfk/r3b.csv',usecols=['delivery_utc','team.pnl_eur','team.net_energy_mwh','market.spread_eur_mwh'])
x=pd.concat([b,a]).drop_duplicates('delivery_utc',keep='last')
x['t']=pd.to_datetime(x.delivery_utc,utc=True);x['day']=x.t.dt.strftime('%Y-%m-%d');x['h']=x.t.dt.hour
x=x[x.day.isin(err)&(x.day<'2028-03-01')]
day=x.groupby('day')['team.pnl_eur'].sum().to_frame('p'); day['e']=day.index.map(err)
print('log days',day.index.min(),day.index.max(),len(day))
print(day.groupby('e').p.agg(['mean','count','std']).round(0))
ok=day[day.e=='ok'].p; bad=day[day.e!='ok'].p
print('welch t bad-ok',stats.ttest_ind(bad,ok,equal_var=False))
for per,(lo,hi) in {'pre 12-01..02-14':('2027-12-01','2028-02-14'),'post 02-15..02-29':('2028-02-15','2028-02-29')}.items():
    g=day[(day.index>=lo)&(day.index<=hi)]
    print(per, 'all',round(g.p.mean()),len(g),' ok-only',round(g[g.e=="ok"].p.mean()),(g.e=="ok").sum(),' bad',round(g[g.e!="ok"].p.mean()),(g.e!="ok").sum())
# next-day effect: day after an error (data staleness)
day['prev_bad']=(day.e.shift(1)!='ok')
print(day[day.e=='ok'].groupby('prev_bad').p.agg(['mean','count']).round(0))
# hour profile of loss on error vs ok days post 02-15
x['e']=x.day.map(err); post=x[x.day>='2028-02-15']
hp=post.groupby(['e','h'])['team.pnl_eur'].sum().unstack(0)
hp=hp/post.groupby('e').day.nunique()
hp['okq']=post[post.e=='ok'].groupby('h')['team.net_energy_mwh'].apply(lambda v:v.abs().mean())
hp['badq']=post[post.e!='ok'].groupby('h')['team.net_energy_mwh'].apply(lambda v:v.abs().mean())
print(hp.round(0).to_string())
