"""Pre-registered candidate for the biggest gap bucket (negative wind-component days):
WFD_g: d_h = g * sw_h, sw_h = spread_per_mw*(equal-weight provider wind - da_view) [EUR/MWh, gate-known]; g in {2,4} MW/EUR.
hist (r2 VM analysis, 2025-07-31..2026-11-22): standalone d*(y - K d).  r3: increment over logged live book
q'=clip(q_us+d,+-180), pnl = q'(y + K q_us - K q') - q_us*y."""
import glob, json, numpy as np, pandas as pd
CAP=180; RUN=pd.Timestamp('2027-05-15')
r2=pd.concat(pd.read_csv(f,usecols=['delivery_utc','phase','market.spread_eur_mwh','forecasts.wind.forecasters_mw',
     'forecasts.wind.da_view_mw','forecasts.wind.spread_per_mw_eur']) for f in sorted(glob.glob('data/live180_incr/r2_*.csv')))
r2=r2[r2.phase=='r2'].dropna()
r2['day']=pd.to_datetime(r2.delivery_utc.str[:10]); r2=r2[r2.day<'2026-11-23']
eq=r2['forecasts.wind.forecasters_mw'].map(lambda s: np.mean(json.loads(s)))
r2['sw']=r2['forecasts.wind.spread_per_mw_eur']*(eq-r2['forecasts.wind.da_view_mw']); r2['y']=r2['market.spread_eur_mwh']
D='data/lead180_runaway/'
f=pd.read_parquet(D+'forecasts.parquet'); f=f[f.variable=='wind']; f['day']=pd.to_datetime(f['day'])
g=f.groupby(['day','hour']).agg(eqw=('forecast','mean'),dv=('da_view','first'),spm=('spread_per_mw','first'))
h=pd.read_parquet(D+'hours.parquet'); h['day']=pd.to_datetime(h['day'])
m=h.set_index(['day','hour']).join(g).reset_index(); m['sw']=m.spm*(m.eqw-m.dv); m['y']=m.spread; m['qu']=m.our_net
t=pd.read_parquet(D+'teams_day.parquet'); t['day']=pd.to_datetime(t['day'])
P=pd.DataFrame({k:t[t.team==v].set_index('day').pnl for k,v in {'EQF':'Els Quantre Fantàstics','Meow':'Meow','us':'bahnaci.cz'}.items()})
X=(m.sw*m.y).groupby(m.day).sum()
for win,msk in [('pre',P.index<RUN),('run',P.index>=RUN)]:
    print(win,'corr(team pnl, wind-fd trader pnl)',{k:round(np.corrcoef(P[k][msk],X[P.index[msk]])[0,1],2) for k in P})
    # partial out us
    e=P.EQF[msk]-np.polyval(np.polyfit(P.us[msk],P.EQF[msk],1),P.us[msk]); print('  EQF resid vs us corr',round(np.corrcoef(e,X[P.index[msk]])[0,1],2))
# bucket check: wind fd on windNeg days
dd=pd.DataFrame({'cw':h.groupby('day').c_wind.sum(),'sw':m.groupby('day').sw.sum()})
print('corr day sw vs c_wind all',round(dd.corr().iloc[0,1],2))
def st(s): s=s.dropna(); return s.mean(), s.mean()/s.std(ddof=1)*np.sqrt(len(s)), len(s)
rows=[]
for gg in (2,4):
  for K in (0.0195,0.03):
    dh=gg*r2.sw.clip(-CAP/gg,CAP/gg); hist=(dh*(r2.y-K*dh)).groupby(r2.day).sum()
    d=gg*m.sw; qp=(m.qu+d).clip(-CAP,CAP); inc=(qp*(m.y+K*m.qu-K*qp)-m.qu*m.y).groupby(m.day).sum()
    hm,ht,hn=st(hist); lm,lt,ln=st(inc)
    ex5=inc.drop(inc.nlargest(5).index).mean(); new60=inc[inc.index>=inc.index.max()-pd.Timedelta(days=59)]
    half=inc.index<inc.index[len(inc)//2]
    z=(ht+lt)/np.sqrt(2)
    tierA=ht>=2 and lm>=0 and ex5>0; tierB=np.sign(hm)==np.sign(lm) and z>=2
    print(f'\nWFD g={gg} K={K}: hist {hm:.0f} (t {ht:.2f}, n {hn})  r3 inc {lm:.0f} (t {lt:.2f}, n {ln}) ex5 {ex5:.0f} worst {inc.min():.0f} '
          f'H1 {inc[half].mean():.0f} H2 {inc[~half].mean():.0f} new60 {new60.mean():.0f} (t {st(new60)[1]:.2f}) run {inc[inc.index>=RUN].mean():.0f} z {z:.2f} A {tierA} B {tierB}')
    print('  by month', inc.groupby(inc.index.to_period('M')).mean().round(0).to_dict())
    print('  hist by year', hist.groupby(hist.index.year).mean().round(0).to_dict())
