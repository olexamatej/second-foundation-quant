"""Harness base for rev_provider: /tmp/audit2a9/h/prep.py verbatim, but the R3 CSV is extended with the
VM agent API GET export data/rev_provider/r3_tail.csv (2027-09-08..09-23) so q0 inputs reach 2027-09-21.
Run: cd /tmp/rev_provider/h && .venv/bin/python <repo>/research/rev_provider/prep.py"""
import sys, json, re, numpy as np, pandas as pd
sys.path.insert(0,'/tmp/sf_r3x/data'); import load
_rc=pd.read_csv
def _read(f,*a,**k):
    d=_rc(f,*a,**k)
    if f.endswith('/r3.csv'):
        d=d[pd.to_datetime(d.delivery_utc,utc=True)<pd.Timestamp('2027-09-08',tz='UTC')]
        d=pd.concat([d,_rc('/home/dev/projects/personal/second-foundation-quant/data/rev_provider/r3_tail.csv')],ignore_index=True)
    return d
load.pd.read_csv=_read
R='/home/dev/projects/personal/second-foundation-quant/'
df=load.load()
keep=['t','day','h','y','q_us','team.pnl_eur','dominant_driver','capacity_phase_mw']+[f'{g}_d{i}' for g in ['wind','solar','load'] for i in range(4)]+['wind_da','solar_da','load_da','th_ann','da']
H=pd.read_parquet(R+'research/deep_audit/r4_E2/out/shat_full.parquet').rename(columns={'delivery_utc':'t'})
H['lag1']=H.s_v2r-H.s_v2
rows=[json.loads(l) for l in open('/tmp/sf_r3x/fresh/shat_all.jsonl')]
L=pd.DataFrame([(pd.Timestamp(p).tz_convert('UTC'),s,r['strategy']) for r in rows for p,s in zip(r['products'],r['s_hat'])],columns=['t','s_post','strat']).drop_duplicates('t',keep='last')
m=df[keep+[f'wind_f{i}' for i in range(4)]].merge(H[['t','s_v2','lag1','drift','thermal','s_final']],on='t',how='left').merge(L,on='t',how='left')
m=m.dropna(subset=['y']).reset_index(drop=True)
# --- reproduce harness shape sh and jump z exactly as shape.py / jump.py
P=m.pivot_table(index='day',columns='h',values='y',aggfunc='first'); P.index=pd.to_datetime(P.index)
ok=P.notna().sum(1)>=20; Rr=P.sub(P.mean(1),axis=0)[ok]; SH={}
for d0 in pd.to_datetime(m.day.unique()):
    w_=Rr[(Rr.index>=d0-pd.Timedelta(days=15))&(Rr.index<d0-pd.Timedelta(days=1))]; SH[d0]=w_.mean() if len(w_)>=7 else None
sh=np.array([(SH[pd.Timestamp(d)][h] if SH[pd.Timestamp(d)] is not None and np.isfinite(SH[pd.Timestamp(d)][h]) else 0.0) for d,h in zip(m.day,m.h)])
wm=m[[f'wind_f{i}' for i in range(4)]].mean(1)
key=pd.Series(wm.values,index=pd.MultiIndex.from_arrays([pd.to_datetime(m.day),m.h])); key=key[~key.index.duplicated()]
zD={}
for d in sorted(set(pd.to_datetime(m.day))):
    a=key.get((d,0)); b=key.get((d-pd.Timedelta(days=1),23))
    zD[d]=(a-b-300)/2300 if (a is not None and b is not None and np.isfinite(a) and np.isfinite(b)) else np.nan
z=pd.to_datetime(m.day).map(zD).astype(float).values
w=np.where(m.h<12,1.0,np.where(m.h<18,0.5,0.0)); C=2*0.0195/0.025
st=m.strat.fillna('')
shp=np.where(st.str.contains('shape14x2'),2.0,0.0)
jmw=st.str.extract(r'-jump(\d+)')[0].astype(float).fillna(0).values
njump=st.str.contains('njump').values; night=(m.h<6).values
LS={d:{int(k):v for k,v in x.items()} for d,x in json.load(open('/tmp/sf_r3x/fresh/live_shape.json')).items()}
shu=np.array([(LS[d].get(int(h),0.0) if d in LS else s_) for d,h,s_ in zip(m.day,m.h,sh)])
tilt=(shp*shu+jmw*np.nan_to_num(z)*w)*C
m['S_post']=m.s_post
m['s_live']=np.where(njump&night,np.nan,m.s_post-tilt)
# validation 1: live night rows under njump == 20*z*C
nz=m.s_post[njump&night]/(20*C); print('njump night check: live/20C vs harness z  maxabs',np.nanmax(np.abs(nz.values-z[njump&night])).round(4),'n',njump.sum()//24)
# validation 2: regress (s_post - v2rb) on harness tilt in tilt-era day rows
V=pd.DataFrame([json.loads(l) for l in open('/tmp/sf_r3x/fresh/v2rb_all.jsonl')]); V['t']=pd.to_datetime(V.delivery_utc,utc=True); V=V.drop_duplicates('t',keep='last')
mm=m.merge(V[['t','s_hat']].rename(columns={'s_hat':'v2rb'}),on='t',how='left')
sel=(tilt!=0)&~night&mm.v2rb.notna().values&np.isfinite(mm.s_post.values)
yy=(mm.s_post-mm.v2rb).values[sel]; xx=tilt[sel]/C
X=np.c_[np.ones(sel.sum()),xx]; b=np.linalg.lstsq(X,yy,rcond=None)[0]; print('regress s_post-v2rb on tilt_mw: slope',b[1].round(3),'(expect',round(C,3),') n',sel.sum())
pre=(tilt==0)&~night&mm.v2rb.notna().values&np.isfinite(mm.s_post.values)&(pd.to_datetime(m.day)>='2026-12-18').values
print('placebo: on pre-tilt days, slope of (s_post-v2rb) on would-be tilt', np.linalg.lstsq(np.c_[np.ones(pre.sum()),(2*sh+40*np.nan_to_num(z)*w)[pre]],(mm.s_post-mm.v2rb).values[pre],rcond=None)[0][1].round(3))
m['S']=np.where(m.t<pd.Timestamp('2026-10-12',tz='UTC'),m.s_final,m.s_live)
m.loc[njump&night,'S']=0.0
print(m.groupby(m.t.dt.to_period('M')).S.apply(lambda s:s.notna().mean()).tail(8).to_string())
print('last day',m.day.max(),'R3 days',m[m.t>=pd.Timestamp('2026-11-23',tz='UTC')].day.nunique())
m['sh']=sh; m['jz']=np.nan_to_num(z); m['jw']=w
m.drop(columns=[f'wind_f{i}' for i in range(4)]+['strat']).to_parquet('base.parquet')
jx=(jmw*np.nan_to_num(z)*w)[sel]; sx=(shp*shu)[sel]
b2=np.linalg.lstsq(np.c_[np.ones(sel.sum()),jx,sx],yy,rcond=None)[0]; print('split slopes: jump',b2[1].round(3),'shape',b2[2].round(3))
