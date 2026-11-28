"""Q2: how binding is the cap at 60/180 MW, calibration slope of Ŝ, and PnL sensitivity to K used in sizing."""
import pandas as pd, numpy as np
h=pd.read_parquet('research/overlay/hist_shat.parquet').dropna(subset=['s_hat']).reset_index(drop=True)
h['day']=h.delivery_utc.dt.floor('D'); end=h.day.max()
K0=0.0195; KDA=0.0087
a=h.s_hat.abs()
print('n hours',len(h),'days',h.day.nunique(),'median |S|',round(a.median(),1))
for L in (20,60,180):
    q=np.minimum(L,a/(2*K0)); print(f'L={L}: share at cap {np.mean(a/(2*K0)>=L):.2f}, mean q {q.mean():.0f} MW, mean q/L {q.mean()/L:.2f}, |S| threshold {2*K0*L:.1f}')
print('quantiles |S|/(2K):',np.round(np.quantile(a/(2*K0),[.1,.25,.5,.75,.9]),0))
# calibration slope spread ~ s_hat (OOS walk-forward predictions)
for lab,sub in (('full',h),('last180',h[h.day>end-pd.Timedelta(days=180)]),('last90',h[h.day>end-pd.Timedelta(days=90)])):
    b=np.polyfit(sub.s_hat,sub.spread,1); print(lab,'slope',round(b[0],2),'icpt',round(b[1],1),'corr',round(np.corrcoef(sub.s_hat,sub.spread)[0,1],3))
def pnl(sub,L,Ksize,Ktrue_r,kda=KDA,shift=0.0):
    s=sub.s_hat.values+shift; q=np.minimum(L,np.abs(s)/(2*Ksize))
    return pd.Series(q*np.sign(s)*sub.spread.values-(Ktrue_r+kda)*q*q).groupby(sub.day.values).sum()
print('\nPnL k EUR @180 MW, rows=K used for sizing, cols=true realised K (DA impact 0.0087 added in truth)')
for lab,sub in (('last90',h[h.day>end-pd.Timedelta(days=90)]),('full',h)):
    rows={}
    for Ks in (0.010,0.015,0.0195,0.025,0.0282,0.035,0.045):
        rows[Ks]={f'Kt={Kt}':round(pnl(sub,180,Ks,Kt).sum()/1e3) for Kt in (0.0,0.010,0.0195,0.030)}
    print(lab); print(pd.DataFrame(rows).T.to_string())
# per-day stats
sub=h[h.day>end-pd.Timedelta(days=90)]
for Ks in (0.0195,0.0282):
    p=pnl(sub,180,Ks,0.0195); print('Ks',Ks,'mean/day',round(p.mean()),'sd',round(p.std()),'worst',round(p.min()))
