import pandas as pd, numpy as np
s=pd.read_parquet('/tmp/sfd/sigs2.parquet'); sp=s.spread
K_IMB=0.0195; K_DA=1.56/180  # EUR/MWh per MW
def ev(pred, mode, c=0.0, kimb=K_IMB):
    m=pred.notna(); p=pred[m]; y=sp[m]
    k=K_DA+kimb
    if mode=='sign': q=np.where(p.abs()>c,180*np.sign(p),0.0)
    else: q=np.clip(p/(2*k),-180,180)
    pnl=q*(y - np.sign(q)*k*np.abs(q))
    d=pd.Series(pnl,index=p.index).groupby(p.index.floor('D')).sum()
    return round(d.mean()), round(d.mean()/d.std()*np.sqrt(len(d)),1), round(np.abs(q).mean())
for k in ['struct_all','ridge_all','wind_rev','hour_mean','returning_outage','struct_load']:
    print(k,'| sign no cost',ev(s[k],'sign',kimb=-K_DA),'| sign +DAimp only',ev(s[k],'sign',kimb=0),'| sign full cost',ev(s[k],'sign'),'| sign thr5',ev(s[k],'sign',5),'| thr10',ev(s[k],'sign',10),'| prop full',ev(s[k],'prop'),'| prop DAimp only',ev(s[k],'prop',kimb=0))
