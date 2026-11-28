import sys; sys.path.insert(0,'/tmp/sfd'); from load import *
import pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
pd.set_option('display.width',250)
n=load('thermal_notices'); n['type']=n.unit_id.str[:3]
print(n.version.value_counts().sort_index())
print('lead days publish->start', ((n.start_utc-n.published_utc)/pd.Timedelta(days=1)).describe())
v1=n[n.version==1]; print('v1 lead<1d share', (((v1.start_utc-v1.published_utc)/pd.Timedelta(hours=1))<36).mean())
print(n.groupby('type').apply(lambda g: pd.Series({'ev':g.event_id.nunique(),'dur_h':((g.end_utc-g.start_utc)/pd.Timedelta(hours=1)).median(),'mw':g.unavailable_mw.median(), 'lead_d':((g.start_utc-g.published_utc)/pd.Timedelta(days=1)).median()})))
# installed thermal = max thermal_announced?
p=pd.read_parquet('/tmp/sfd/master.parquet')
print('thermal_announced max', p.thermal_announced_mw.max(), 'avail max', p.thermal_available_mw.max())
# compute as-of-gate announced unavailable per hour and compare with thermal_announced
hrs=p.index
def unavail(asof, t):
    m=n[n.published_utc<=asof]
    m=m.sort_values('version').groupby('event_id').tail(1)
    m=m[(m.start_utc<=t)&(m.end_utc>t)]
    return m.unavailable_mw.sum()
sample=hrs[::97][:150]
rows=[]
for t in sample:
    g=p.at[t,'gate_utc']
    rows.append(dict(t=t,ann=p.at[t,'thermal_announced_mw'],u_gate=unavail(g,t),u_final=unavail(pd.Timestamp('2030-01-01',tz='UTC'),t),avail=p.at[t,'thermal_available_mw']))
r=pd.DataFrame(rows); r['cap_impl']=r.ann+r.u_gate; r['real_minus_finalnotice']=r.avail-(r.cap_impl-r.u_final)
print(r.describe().T)
