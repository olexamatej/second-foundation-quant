"""re7: current-period (10-30..latest) deep dive vs Aug-Oct. Inputs: /tmp/re7/mkt.jsonl (GET api/game/data), runs/live/pnl.jsonl, /tmp/sfm/pnl.jsonl, Ŝ logs."""
import sys, numpy as np, pandas as pd
sys.path.insert(0,'/tmp/re7'); from load import market, ours, shat
pd.set_option('display.width',200); pd.set_option('display.max_columns',30)
C=60
m=market(); last_full=m.groupby('day').h.nunique(); full_days=last_full[last_full==24].index
m=m[m.day.isin(full_days)]
def per(d): return 'A_aug-oct' if '2025-07-31'<=d<='2025-10-29' else ('B_nov-dec' if d>='2025-10-30' else 'pre')
m['per']=m.day.map(per); m=m[m.per!='pre']
blk=lambda h: '00-05' if h<6 else '06-10' if h<11 else '11-16' if h<17 else '17-19' if h<20 else '20-23'
m['blk']=m.h.map(blk)
def tt(x): x=np.asarray(x,float); return x.mean()/x.std(ddof=1)*np.sqrt(len(x)) if len(x)>2 else np.nan
print('== spread by hour block (mean €/MWh, t over days) ==')
bd=m.groupby(['per','day','blk']).s.mean().unstack('blk')
print(pd.concat({'mean':bd.groupby('per').mean(),'t':bd.groupby('per').agg(tt)},axis=1).round(2))
print('\n== DA level, |s|, sd ==')
print(m.groupby('per').agg(da=('da','mean'),s=('s','mean'),abs_s=('s',lambda x:x.abs().mean()),sd=('s','std')).round(2))
# daily strategies
D=m.groupby('day').apply(lambda x: pd.Series(dict(
  full_buy=C*x.s.sum(), hourly_bias=C*(x[x.h.between(6,16)].s.sum()-x[x.h>=20].s.sum()),
  oracle=C*x.s.abs().sum(), morn=x[x.h<=10].s.mean())),include_groups=False)
D['lag1']=np.sign(D.morn.shift(1))*D.full_buy
D['lag1_hb']=np.sign(D.morn.shift(1))*D.hourly_bias
D['per']=D.index.map(per); D['wk']=pd.to_datetime(D.index).to_period('W-SUN').astype(str).str[:10]
o=ours(); od=o.groupby('day').agg(ours=('pnl','sum'),netpos=('pos','sum'),strategy=('strategy','first'))
D=D.join(od)
D['dow']=pd.to_datetime(D.index).day_name().str[:3]
print('\n== daily strategy PnL per period (k€/day, t) ==')
cols=['full_buy','hourly_bias','lag1','lag1_hb','ours','oracle']
for p,g in D.groupby('per'):
    gg=g[g.ours.notna()]
    print(p,'n=',len(g),' ours-days n=',len(gg))
    print('  all days :',{c:(round(g[c].mean()/1e3,2),round(tt(g[c].dropna()),2)) for c in cols})
    print('  our days :',{c:(round(gg[c].mean()/1e3,2),round(tt(gg[c].dropna()),2)) for c in cols})
print('\n== weekly (k€/day) ==')
print(D.groupby('wk').agg(n=('full_buy','size'),full_buy=('full_buy','mean'),hb=('hourly_bias','mean'),lag1=('lag1','mean'),ours=('ours','mean'),
    s_06_16=('full_buy',lambda x:np.nan)).drop(columns='s_06_16').div([1,1e3,1e3,1e3,1e3]).round(2).tail(22))
wkb=m.groupby([pd.to_datetime(m.day).dt.to_period('W-SUN').astype(str).str[:10],'blk']).s.mean().unstack().round(1)
print(wkb.tail(22))
D.to_csv('/tmp/re7/daily.csv')
# hourly join for ours
sh=shat(); m2=m.merge(o,on=['day','h'],how='inner'); m2['shat']=m2.t.map(sh)
m2=m2[m2.pos.notna()]
m2.to_csv('/tmp/re7/hourly_ours.csv',index=False)
