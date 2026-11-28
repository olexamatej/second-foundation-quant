import pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
pd.set_option('display.width',250); pd.set_option('display.max_columns',40)
d=pd.read_parquet('/tmp/sfd/q15.parquet')
P=[f'forecaster_{i}' for i in range(1,5)]
truth={'solar':'solar_mw','wind':'wind_mw','load':'demand_mw'}
rows=[]
for t,tc in truth.items():
    for x in P+['bl']:
        col=f'{t}_{x}' if x!='bl' else {'solar':'sol_bl','wind':'win_bl','load':'load_bl'}[t]
        e=d[tc]-d[col]
        m=(d[tc]>0)|(t!='solar')
        rows.append(dict(tech=t,prov=x,bias=e[m].mean(),mae=e[m].abs().mean(),rmse=np.sqrt((e[m]**2).mean()),corr_err_spread=np.corrcoef(e[m],d.spread_eur_mwh[m])[0,1]))
print(pd.DataFrame(rows).round(1).to_string())
# by hour bias for each provider rmse
for t,tc in truth.items():
    tab=pd.DataFrame({x:(d[tc]-d[f'{t}_{x}']).groupby(d.h).apply(lambda e: np.sqrt((e**2).mean())) for x in P})
    print(t,'RMSE by hour (best provider)'); print(tab.round(0).T.to_string())
    tab=pd.DataFrame({x:(d[tc]-d[f'{t}_{x}']).groupby(d.h).mean() for x in P})
    print(t,'BIAS by hour'); print(tab.round(0).T.to_string())
# error correlation across providers
for t,tc in truth.items():
    E=pd.DataFrame({x:d[tc]-d[f'{t}_{x}'] for x in P}); print(t,'err corr'); print(E.corr().round(2))
