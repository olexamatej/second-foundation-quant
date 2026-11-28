import pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
df=pd.read_parquet('/tmp/sfd/gate.parquet'); df=df[df.spread_eur_mwh.notna()]
def ols(y,X,names):
    X=np.column_stack([np.ones(len(y))]+[np.asarray(x,float) for x in X]); b,*_=np.linalg.lstsq(X,y,rcond=None); r=y-X@b
    print(dict(zip(['c']+names,b.round(4))),'R2 %.3f rmse %.1f'%(1-r.var()/y.var(),r.std())); return r
imb=(df.solar_mw-df.solar_da)+(df.wind_mw-df.wind_da)-(df.demand_mw-df.load_da)
dT=df.thermal_available_mw-df.thermal_announced_mw
r=ols(df.spread_eur_mwh.values,[imb,dT],['imb','dT'])
ols(r,[df.gas_px,df.coal_px,df.co2_px],['gas','coal','co2'])
ols(df.spread_eur_mwh.values,[imb,dT,imb*df.gas_px/20,imb*df.day_ahead_price_eur_mwh/100],['imb','dT','imb*gas/20','imb*DA/100'])
resid=df.load_da-df.solar_da-df.wind_da
ols(df.day_ahead_price_eur_mwh.values,[resid,df.thermal_announced_mw,df.gas_px,df.coal_px,df.co2_px],['resid_load','th_ann','gas','coal','co2'])
ols(df.realised_price_eur_mwh.values,[df.demand_mw-df.solar_mw-df.wind_mw,df.thermal_available_mw,df.gas_px,df.coal_px,df.co2_px],['resid_real','th_av','gas','coal','co2'])
# clearing tech: DA price vs fuel-implied marginal cost of CCG (gas/0.55+0.37*co2) and coal (coal/0.4+0.9*co2)
df['ccg']=df.gas_px/0.55+0.37*df.co2_px; df['coa']=df.coal_px/0.40+0.85*df.co2_px
print(df[['day_ahead_price_eur_mwh','ccg','coa']].describe().round(1).T)
print('corr gas,coal,co2 daily', df[['gas_px','coal_px','co2_px']].resample('D').mean().corr().round(2))
