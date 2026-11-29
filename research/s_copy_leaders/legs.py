"""Inferred rival block books (causal, D-21..D-2) + copy legs + linear proxy + placebo. See PREREG.md."""
import json, sys, numpy as np, pandas as pd
from scipy.optimize import lsq_linear
ROOT='/home/dev/projects/personal/second-foundation-quant'
ids=json.load(open('/tmp/sfk/cmp/ids.json')); nm=ids['names']
NAMES={'bahnaci.cz':'us','Els Quantre Fantàstics':'eqf','2Good2BeTrue':'g2','Meow':'meow'}
p=pd.read_parquet(ROOT+'/data/lead180_runaway/teams_day.parquet'); p['day']=p.day.dt.strftime('%Y-%m-%d')
A=p[p.team.isin(NAMES)].pivot_table(index='day',columns='team',values='pnl').rename(columns=NAMES)
d=pd.read_csv('/tmp/sfk/cmp/daily_teams.csv',index_col=0); d.columns=[NAMES.get(nm.get(c,''),c) for c in d.columns]
P=pd.concat([A,d[list(NAMES.values())]]).sort_index(); P=P[~P.index.duplicated(keep='last')]
H=pd.concat([pd.read_csv(f,usecols=['delivery_utc','market.spread_eur_mwh','team.net_energy_mwh']) for f in ['/tmp/sfk/full_r3.csv','/tmp/sfk/cmp/r3new.csv']]).drop_duplicates('delivery_utc',keep='last')
t=pd.to_datetime(H.delivery_utc,utc=True); H['day']=t.dt.strftime('%Y-%m-%d'); H['h']=t.dt.hour
H=H.rename(columns={'market.spread_eur_mwh':'s','team.net_energy_mwh':'q0'}); H=H[H.s.notna()&(H.day>='2026-11-23')].sort_values(['day','h'])
BL=[range(0,6),range(6,8),range(8,16),range(16,20),range(20,24)]; H['b']=H.h.map({x:i for i,v in enumerate(BL) for x in v})
S=H.pivot_table(index='day',columns='b',values='s',aggfunc='sum')
S=S[S.notna().all(axis=1)]
def fit(X,y):
    lam=0.1*np.mean((X**2).sum(0)); Xa=np.vstack([X,np.sqrt(lam)*np.eye(5)]); ya=np.r_[y,np.zeros(5)]
    return lsq_linear(Xa,ya,bounds=(-180,180)).x
def books(team, shift=0):
    y=P[team].dropna()
    if shift: y=pd.Series(np.roll(y.values,shift),index=y.index)
    days=[x for x in S.index if x in y.index]; out={}
    alld=pd.date_range('2026-11-23','2028-04-26').strftime('%Y-%m-%d')
    for D in alld:
        lo=(pd.Timestamp(D)-pd.Timedelta(days=21)).strftime('%Y-%m-%d'); hi=(pd.Timestamp(D)-pd.Timedelta(days=2)).strftime('%Y-%m-%d')
        w=[x for x in days if lo<=x<=hi]
        if len(w)<15: continue
        out[D]=fit(S.loc[w].values,y.loc[w].values)
    return pd.DataFrame(out,index=range(5)).T
def leg_hourly(Bk,f=0.25):
    m=H[['day','h','b']].copy(); arr=np.full(len(m),np.nan)
    ok=m.day.isin(Bk.index).values
    arr[ok]=Bk.reindex(m.day[ok]).values[np.arange(ok.sum()),m.b[ok].values]
    return pd.Series(f*arr,index=H.index)
ERAS=[('R3a winter 26/27','2026-12-01','2027-04-01'),('S27 summer','2027-04-01','2027-09-19'),('2028 Feb-Apr25','2028-02-01','2028-04-26'),('new60 (28-02-25..)','2028-02-25','2028-04-26')]
def proxy(leg,K):
    q0=H.q0.fillna(0); dq=(np.clip(q0+leg.fillna(0),-180,180)-q0)
    return (dq*H.s-K*dq*(q0+dq)).groupby(H.day).sum(), dq
def stats(x):
    x=x.dropna(); n=len(x); t=x.mean()/x.std()*np.sqrt(n) if n>2 else np.nan; mo=x.groupby(x.index.str[:7]).mean()
    return dict(n=n,mean=round(x.mean()),t=round(t,2),ex5=round(x.sort_values().iloc[:-5].mean()),worst=round(x.min()),mo=f"{(mo>0).sum()}/{len(mo)}")
if __name__=='__main__':
    import os
    B=pd.read_pickle('books.pkl') if os.path.exists('books.pkl') else {k:books(k) for k in ['eqf','g2','meow','us']}
    pd.to_pickle(B,'books.pkl')
    # fit sanity on us: inferred vs actual block mean net
    OQ=H.pivot_table(index='day',columns='b',values='q0',aggfunc='mean'); OA=OQ.rolling(20).mean().shift(2).reindex(B['us'].index)
    print('us inferred vs actual trailing block net corr:',[round(B['us'][i].corr(OA[i]),2) for i in range(5)], 'MAE',round(np.nanmean((B['us']-OA).abs().values),1))
    for k in ['eqf','g2','meow']: print(k,'mean inferred book by era', {lab:B[k].loc[a:b].mean().round().tolist() for lab,a,b in ERAS[:3]})
    L={'CP_EQF':leg_hourly(B['eqf']),'CP_G2':leg_hourly(B['g2']),'CP_TOP3':leg_hourly((B['eqf']+B['g2']+B['meow'])/3)}
    pd.DataFrame({k:v for k,v in L.items()}).assign(day=H.day,h=H.h).to_parquet('legs_hourly.parquet')
    rows=[]
    for n,leg in L.items():
        for K in (0.0195,0.03):
            inc,dq=proxy(leg,K); pd.to_pickle(inc,f'inc_{n}_{K}.pkl')
            ts=[]
            for lab,a,b in ERAS:
                s=stats(inc.loc[a:b]); s.update(cfg=n,K=K,era=lab,mdq=round(dq[(H.day>=a)&(H.day<b)].abs().mean(),1)); rows.append(s)
                if lab in ('S27 summer','2028 Feb-Apr25','R3a winter 26/27'): ts.append(s['t'])
            rows.append(dict(cfg=n,K=K,era='z(3 eras)',t=round(sum(ts)/np.sqrt(3),2)))
    R=pd.DataFrame(rows); print(R.to_string(index=False)); R.to_csv('out_proxy.csv',index=False)
