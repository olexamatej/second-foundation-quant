import json, numpy as np, pandas as pd, glob
w1=pd.read_parquet('research/sf60_refit/shat_w1.parquet').s; base=pd.read_parquet('research/sf60_refit/shat_base.parquet').s
w1.index=pd.to_datetime(w1.index,utc=True); base.index=pd.to_datetime(base.index,utc=True)
lg=pd.DataFrame([json.loads(l) for l in open('/tmp/sfvm/v2rb_shat.jsonl')]); lg['t']=pd.to_datetime(lg.delivery_utc,utc=True)
lg=lg.drop_duplicates('t',keep='last').set_index('t').s_hat
sp={}
for f in glob.glob('/tmp/sfrefit/rd_*.json'):
    for r in json.load(open(f))['market']:
        if r['realised_available']: sp[pd.Timestamp(r['delivery_start']).tz_convert('UTC')]=r['spread_eur_mwh']
sp=pd.Series(sp); sp.index=pd.to_datetime(sp.index,utc=True)
ix=lg.index.intersection(w1.index).intersection(sp.index)
def pnl(S):
    S=pd.Series(S.to_numpy(),index=ix); q=np.sign(S)*np.minimum(60,np.abs(S)/0.039); p=q*sp[ix]-0.02*q*q; return p.groupby(ix.floor('D')).sum()
L,W,B=pnl(lg[ix]),pnl(w1[ix]),pnl(base[ix])
for name,a in (('w1 - live',W-L),('base(reduced) - live',B-L)):
  for lab,sel in (('all',a.index>=a.index.min()),('<Jul',a.index<pd.Timestamp('2025-07-01',tz='UTC')),('Jul+',a.index>=pd.Timestamp('2025-07-01',tz='UTC'))):
    d=a[sel]; print(f"{name:22s}{lab:5s} n{len(d):4d} Δ {d.sum()/1e3:+7.0f}k t {d.mean()/(d.std()/np.sqrt(len(d))):+.2f} ex5 {d.sort_values().iloc[:-5].sum()/1e3:+.0f}k")
print('live total k',L.sum()/1e3, 'hit live/w1 Jul+', *[ (np.sign(x[ix][ix>=pd.Timestamp('2025-07-01',tz='UTC')])==np.sign(sp[ix][ix>=pd.Timestamp('2025-07-01',tz='UTC')])).mean().round(3) for x in (lg,w1)])
