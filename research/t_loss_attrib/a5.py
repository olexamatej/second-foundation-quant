# Pre-registered: shape lookback 7 / 28 days (x2 MW/EUR) and 14 d x1, as increments over the live net (team.net_energy_mwh).
import pandas as pd, numpy as np
def load(f):
    x=pd.read_csv(f,usecols=['delivery_utc','market.spread_eur_mwh','team.net_energy_mwh','capacity_phase_mw'])
    x['t']=pd.to_datetime(x.delivery_utc,utc=True); x['day']=x.t.dt.normalize().dt.tz_localize(None); x['h']=x.t.dt.hour; return x
a=pd.concat([load('/tmp/sfk/full_r2.csv'),load('/tmp/sfk/full_r3.csv'),load('/tmp/sfk/r3_live.csv')]).drop_duplicates('delivery_utc',keep='last')
a=a[a.day<'2028-03-01'].dropna(subset=['market.spread_eur_mwh'])
S=a.pivot_table(index='day',columns='h',values='market.spread_eur_mwh'); Q=a.pivot_table(index='day',columns='h',values='team.net_energy_mwh').reindex_like(S).fillna(0)
cap=a.groupby('day').capacity_phase_mw.median().reindex(S.index)
dev=S.sub(S.mean(1),axis=0)
def shape(n): return dev.rolling(n,min_periods=max(3,n//2)).mean().shift(2)  # ends D-2
base=shape(14)*2
cfg={'L7x2':shape(7)*2,'L28x2':shape(28)*2,'L14x1':shape(14)*1}
day_mask=np.array([h>=6 for h in S.columns])
for K in [0.0195,0.03]:
  for name,new in cfg.items():
    dq=((new-base)*day_mask).fillna(0)*(cap.values[:,None]/180)  # shape MW scale with cap
    q=Q; s0=S+K*q
    qn=(q+dq).clip(-cap.values[:,None],cap.values[:,None])
    d=((qn*(s0-K*qn))-(q*(s0-K*q))).sum(1)
    d=d[base.notna().any(axis=1)]
    out=[]
    eras={'R2a':('2025-07-31','2026-03-31'),'R2b':('2026-04-01','2026-11-22'),'R3':('2026-11-23','2028-02-29'),'new60':('2027-12-31','2028-02-29'),'post02-15':('2028-02-15','2028-02-29')}
    zs=[]
    for e,(lo,hi) in eras.items():
        x=d[(d.index>=lo)&(d.index<=hi)]; sc=180/cap[x.index] if e.startswith('R2') else 1
        x=x*sc; t=x.mean()/x.std()*np.sqrt(len(x)); out.append(f"{e} {x.mean():+.0f} t{t:+.2f}")
        if e in('R2a','R2b','R3'): zs.append(t)
    r3=d[d.index>='2026-11-23']; ex5=r3.drop(r3.nlargest(5).index).mean()
    print(f"K{K} {name}: "+' | '.join(out)+f" | R3ex5 {ex5:+.0f} worst {r3.min():+.0f} zcomb {sum(zs)/np.sqrt(3):+.2f}")
# shape leg itself vs a lag-0 oracle: does yesterday-known shape still predict? corr of shape14 with realised dev, by month
c=pd.Series({m:np.corrcoef(base.loc[g.index].values[:,6:].ravel()[~np.isnan(base.loc[g.index].values[:,6:].ravel())], dev.loc[g.index].values[:,6:].ravel()[~np.isnan(base.loc[g.index].values[:,6:].ravel())])[0,1] for m,g in dev[dev.index>='2027-09-01'].groupby(dev.index[dev.index>='2027-09-01'].to_period('M'))})
print('corr(shape14 tilt, realised hour dev) by month:',c.round(2).to_dict())
