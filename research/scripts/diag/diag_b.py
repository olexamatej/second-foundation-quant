import json, numpy as np
D='runs/live/diag/'
c=json.load(open(D+'curves_r0.json')); r=json.load(open(D+'results_r0.json'))
def clear(p,dd=0.0):
    pr=np.array(p['price_eur_mwh']); S=np.array(p['cumulative_supply_mw']); Dm=np.array(p['cumulative_demand_mw'])+dd
    i=np.argmax(S>=Dm); return pr[i]
for hr in range(4,10):
    p=c['products'][hr]; da=r['prices'][hr]['day_ahead_price_eur_mwh']
    print(hr,'DA %.2f  curve %.2f  -20MW %.2f  -200MW %.2f  -400MW %.2f'%(da,clear(p),clear(p,-20),clear(p,-200),clear(p,-400)))
p=c['products'][6]; pr=np.array(p['price_eur_mwh']); i=np.searchsorted(pr,99.8)
print(list(zip(pr[i-3:i+3],np.array(p['cumulative_supply_mw'])[i-3:i+3],np.array(p['cumulative_demand_mw'])[i-3:i+3])))
