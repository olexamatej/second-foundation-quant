import json, numpy as np
d=json.load(open('runs/live/diag/round_data_r0.json'))
print(d.keys())
o={x['delivery_utc'][:13]:x for x in d['outlook']}
for f in d.get('realised_fundamentals',[])[3:12]:
    k=f['delivery_start'][:13]; x=o.get(k,{})
    wv=0.664*x['wind_forecaster_1']+0.212*x['wind_forecaster_2']+0.054*x['wind_forecaster_3']+0.070*x['wind_forecaster_4']
    sv=0.366*x['solar_forecaster_1']+0.069*x['solar_forecaster_2']+0.377*x['solar_forecaster_3']+0.188*x['solar_forecaster_4']
    lv=np.mean([x[f'load_forecaster_{i}'] for i in range(1,5)])
    dw,ds,dl,dt=f['wind_mw']-wv,f['solar_mw']-sv,f['demand_mw']-lv,f['thermal_available_mw']-x['thermal_announced_mw']
    pred=-0.80-0.0195*ds-0.0191*dw+0.0211*dl-0.0100*dt
    print(k,'dwind %+.0f dsolar %+.0f dload %+.0f dtherm %+.0f  model spread %+.1f'%(dw,ds,dl,dt,pred))
