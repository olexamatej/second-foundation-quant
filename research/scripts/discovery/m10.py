import sys; sys.path.insert(0,'/home/dev/projects/personal/second-foundation-quant')
import pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
from bot.features import *
pd.set_option('display.width',250)
H='/home/dev/projects/personal/second-foundation-quant/data/history/bf318d540b5eada3e4afe38afe0c48655caa0b6ba33acfc8f43970ff12353c3f'
df=pd.read_parquet('/tmp/sfd/gate.parquet'); df=df[df.spread_eur_mwh.notna()].copy()
n=load_category(H,'thermal_notices')
cap=33925.0
# per delivery day: gate-known unavailable vs final notices
days=sorted(set(df.index.floor('D')))
ug=[];uf=[]
final=notices_as_of(n,pd.Timestamp('2030-01-01',tz='UTC'))
for d in days:
    hrs=df.index[df.index.floor('D')==d]
    g=d-pd.Timedelta(hours=12)
    ug.append(notice_unavailable_hourly(n,hrs,g)); 
U=pd.concat(ug); df['u_gate']=U
hrs=df.index
def unav_final(hrs):
    return notice_unavailable_hourly(n,hrs,pd.Timestamp('2030-01-01',tz='UTC'))
df['u_final']=unav_final(df.index)
df['ann_chk']=cap-df.u_gate-df.thermal_announced_mw
print('announced = 33925 - gate notices ? residual', df.ann_chk.describe().round(1).to_dict())
df['dT']=df.thermal_available_mw-df.thermal_announced_mw
df['post_gate_notices']=-(df.u_final-df.u_gate)
df['unexplained']=df.thermal_available_mw-(cap-df.u_final)
print(df[['dT','post_gate_notices','unexplained']].describe().round(1).T)
print('corr dT ~ post_gate_notices', np.corrcoef(df.dT,df.post_gate_notices)[0,1])
# spread effect of thermal pieces
def ols(y,X,names):
    X=np.column_stack([np.ones(len(y))]+[np.asarray(x,float) for x in X]); b,*_=np.linalg.lstsq(X,y,rcond=None); r=y-X@b
    print(dict(zip(['c']+names,b.round(5))),'R2 %.4f'%(1-r.var()/y.var()))
imbR=(df.solar_mw-df.solar_da)+(df.wind_mw-df.wind_da)-(df.demand_mw-df.load_da)
ols(df.spread_eur_mwh.values,[imbR,df.post_gate_notices,df.unexplained],['imbR','postgate','unexpl'])
# gate-known predictor of dT: hours of outages ending within delivery day (extension risk), count of active
df.to_parquet('/tmp/sfd/gate2.parquet')
