import glob, sys, time, numpy as np, pandas as pd
t0=time.time(); sys.path.insert(0,'/home/dev/projects/personal/second-foundation-quant/bot'); import impact as im; print('import ms',(time.time()-t0)*1e3)
H='/home/dev/projects/personal/second-foundation-quant/data/history/bf318d540b5eada3e4afe38afe0c48655caa0b6ba33acfc8f43970ff12353c3f'
c=pd.read_parquet(H+'/day_ahead_curves/2024-06.parquet'); P=pd.read_parquet(H+'/prices_hourly/2024-06.parquet').set_index('delivery_utc')
day=c[c.delivery_utc.dt.day==15]; gs=[(t,d.price_eur_mwh.values,d.cumulative_supply_mw.values,d.cumulative_demand_mw.values) for t,d in day.groupby('delivery_utc')]
t0=time.time()
for t,p,S,D in gs:
    pr,_=im.clear(p,S,D); assert abs(pr-P.at[t,'day_ahead_price_eur_mwh'])<1e-9
    a=im.impact(p,S,D,'buy',180); b=im.impact_taker(p,S,D,'buy',[180])[0]; assert abs(a-b)<1e-9,(a,b)
    a=im.impact(p,S,D,'sell',60); b=im.impact_taker(p,S,D,'sell',[60])[0]; assert abs(a-b)<1e-9
    for side,lim in (('buy',pr+0.5),('sell',pr-0.5),('buy',pr-5),('sell',pr+5),('buy',pr),('sell',pr)):
        cp,fill=im.clear_with_order(p,S,D,side,180,lim)
        assert 0<=fill<=180
        if fill>0: assert (cp<=lim+1e-9 if side=='buy' else cp>=lim-1e-9)
print('per-day ms (24h x 8 clears)',(time.time()-t0)*1e3)
t0=time.time(); [im.optimal_volume(s,h,180) for h in range(24) for s in (2,5)]; print('optimal_volume 48 calls ms',(time.time()-t0)*1e3)
for s in (0.5,1,2,3,4,6,10): print('s',s,'v*',im.optimal_volume(s,12,180),'v* others=1000',im.optimal_volume(s,12,180,others_mw=1000), 'sell', im.optimal_volume(-s,12,180))
print(im.impact_mw(12,'buy',180), im.impact_mw(12,'buy',180,others_mw=5000), im.limit_price(100,8), im.limit_price(100,-8))
