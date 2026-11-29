import pandas as pd, numpy as np, json
from scipy import stats
# crowd: rivals by day
t=json.load(open('research/t_loss_attrib/teams_now.json'))
dl=pd.DataFrame(t['daily']); dl=dl[(dl.day>='2028-01-15')&(dl.day<='2028-03-05')].sort_values('day')
us='f7a291e5-ff86-4e3c-9bc3-8fb727747b43'
pp=pd.DataFrame(list(dl.published_pnl_eur),index=dl.day)
names={x['team_id']:x['team_name'] for x in t['teams']}
pp.columns=[names.get(c,c[:6]) for c in pp.columns]
pp['era']=np.where(pp.index>='2028-02-15','post','pre')
print(pp.groupby('era').mean().T.round(0).sort_values('post'))
rv=pp.drop(columns=['era','bahnaci.cz'])
print('corr(us, rival mean) pre/post',[round(np.corrcoef(pp.loc[pp.era==e,'bahnaci.cz'],rv[pp.era==e].mean(1))[0,1],2) for e in ['pre','post']])
print(dl.groupby(dl.day>='2028-02-15')[['our_day_rank','wrong_side_cost_eur','underfill_cost_eur','beating_us_count']].mean().round(0))
print(dl.groupby(dl.day>='2028-02-15').regime.value_counts())
# regime: spread by hour block pre/post, plus last year same window
def load(f):
    x=pd.read_csv(f,usecols=['delivery_utc','market.spread_eur_mwh','team.pnl_eur','team.net_energy_mwh','forecasts.solar.da_view_mw','forecasts.solar.realised_mw','capacity_phase_mw'])
    x['t']=pd.to_datetime(x.delivery_utc,utc=True); x['day']=x.t.dt.strftime('%Y-%m-%d'); x['h']=x.t.dt.hour; return x
a=pd.concat([load('/tmp/sfk/full_r2.csv'),load('/tmp/sfk/full_r3.csv'),load('/tmp/sfk/r3_live.csv')]).drop_duplicates('delivery_utc',keep='last')
a=a[a.day<'2028-03-01']
blk=lambda h:'00-05' if h<6 else '06-09' if h<10 else '10-16' if h<17 else '17-23'
a['blk']=a.h.map(blk); a['serr']=a['forecasts.solar.realised_mw']-a['forecasts.solar.da_view_mw']
wins={'2026 01-15..02-14':('2026-01-15','2026-02-14'),'2026 02-15..03-15':('2026-02-15','2026-03-15'),
      '2027 01-15..02-14':('2027-01-15','2027-02-14'),'2027 02-15..03-15':('2027-02-15','2027-03-15'),
      '2028 01-15..02-14':('2028-01-15','2028-02-14'),'2028 02-15..02-29':('2028-02-15','2028-02-29')}
rows=[]
for k,(lo,hi) in wins.items():
    g=a[(a.day>=lo)&(a.day<=hi)]; nd=g.day.nunique(); cap=g.capacity_phase_mw.median()
    dp=g.groupby('day')['team.pnl_eur'].sum()
    r={'win':k,'cap':cap,'n':nd,'pnl/d':dp.mean(),'t':dp.mean()/dp.std()*np.sqrt(nd),'pnl/d@180':dp.mean()*180/cap}
    for b,gb in g.groupby('blk'):
        r['s'+b]=gb['market.spread_eur_mwh'].mean(); r['p'+b]=gb['team.pnl_eur'].sum()/nd
    m=g[(g.h>=10)&(g.h<=15)]; r['midpos%']=(m.groupby('day')['market.spread_eur_mwh'].mean()>0).mean()*100
    r['solDA']=m['forecasts.solar.da_view_mw'].mean(); r['solerr']=m.serr.mean()
    rows.append(r)
print(pd.DataFrame(rows).set_index('win').round(1).T.to_string())
