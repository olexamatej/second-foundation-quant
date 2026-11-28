import sys, time; sys.path.insert(0,'/home/dev/projects/personal/second-foundation-quant')
import pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
from bot.features import *
H='/home/dev/projects/personal/second-foundation-quant/data/history/bf318d540b5eada3e4afe38afe0c48655caa0b6ba33acfc8f43970ff12353c3f'
t0=time.time(); G=gate_frame(H); print('gate_frame s %.1f'%(time.time()-t0))
G=G[G.spread_eur_mwh.notna()]
months=G.index.to_period('M'); tm=sorted(set(months))[3:]
pred=pd.Series(np.nan,index=G.index)
for m in tm:
    mod=fit_struct_model(G[months<m]); te=months==m
    pred[te]=predict_spread(mod,G[te]).spread_hat
old=pd.read_parquet('/tmp/sfd/sigs2.parquet').struct_all
print('parity vs research struct_all max abs diff', (pred-old).abs().max())
pnl=180*np.sign(pred)*G.spread_eur_mwh; d=pnl.dropna().groupby(pnl.dropna().index.floor('D')).sum(); print('EUR/day %.0f t %.1f'%(d.mean(),d.mean()/d.std()*np.sqrt(len(d))))
# live path parity on a few days using raw feed rows
t0=time.time(); mod=fit_struct_model(G); print('fit all s %.2f'%(time.time()-t0))
fc=load_category(H,'forecasts'); nt=load_category(H,'thermal_notices')
for day in ['2023-03-05','2024-06-15','2024-12-30']:
    d0=pd.Timestamp(day,tz='UTC'); prods=pd.date_range(d0,periods=24,freq='h')
    rows=fc[(fc.value_date_utc>=d0)&(fc.value_date_utc<d0+pd.Timedelta(days=1))]
    rows=rows.assign(**{c:rows[c].astype(str) for c in ['create_date_utc','value_date_utc']}).to_dict('records')  # API-like strings
    nrows=nt.assign(**{c:nt[c].astype(str) for c in ['published_utc','start_utc','end_utc']}).to_dict('records')
    t0=time.time(); X=gate_inputs([p.isoformat() for p in prods],rows,nrows); P=predict_spread(mod,X); dt=time.time()-t0
    ref=predict_spread(mod,G.reindex(prods))
    cols=run_columns('wind')+['wind_da','solar_da','load_da','returning_outage_mw']
    print(day,'gate_inputs+predict s %.3f'%dt,'feature max diff %.2e'%np.nanmax(np.abs(X[cols].values-G.reindex(prods)[cols].values)),'pred diff %.2e'%np.nanmax(np.abs(P.spread_hat.values-ref.spread_hat.values)))
# missing-run fallback: drop the l1 run of wind F1
rows2=[r for r in rows if not (r['technology']=='wind' and r['forecaster']=='forecaster_1' and r['create_date_utc'].startswith('2024-12-29 11'))]
X2=gate_inputs([p.isoformat() for p in prods],rows2,nrows); print('fallback ok, wind_f1 uses l9:', np.allclose(X2.wind_forecaster_1, X2.wind_forecaster_1_l9), len(rows)-len(rows2),'rows dropped')
print(P.round(2).head(6).to_string())
