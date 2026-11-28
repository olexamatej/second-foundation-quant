import json, itertools, numpy as np
r=json.load(open('runs/live/diag/results_r0.json'))
sp=np.array([p['spread_eur_mwh'] for p in r['prices']][:12])
DA=np.array([p['day_ahead_price_eur_mwh'] for p in r['prices']])
print('sum spreads 0-11', sp.sum(), ' full-day', sum(p['spread_eur_mwh'] for p in r['prices']))
print('first_session +1MW sell h1:', -sp[1])
# nahé check
nb=[61.41,57.45,54.95,59.45,57.96,90.23,95.07,122.83,151.19,122.0,103.27,101.05]
pn=sum(20*sp[h]*(nb[h]>=DA[h]) - 20*sp[h]*(nb[h]+10<=DA[h]) for h in range(12)); print('nahe bracket 20MW', pn)
els=sum(20*sp[h] if h in (3,5,6,7,8,9,10,11) else -20*sp[h] for h in range(12)); print('Els', els)
print('MarginCall 20 buy all', 20*sp.sum())
print('ours', 20*(sp[6]+sp[7]))
targets={'Gaians':-10403,'Meow':-3245,'Shift':-361.57,'aLLMighty':-30.24}
combos=np.array(list(itertools.product((-1,0,1),repeat=12)))
vals=combos@sp
for name,t in targets.items():
    for vol in (20,1,10,5):
        idx=np.where(np.abs(vals*vol-t)<1.0)[0]
        for i in idx[:6]: print(name,vol,'MW', ''.join({-1:'S',0:'.',1:'B'}[x] for x in combos[i]), round(vals[i]*vol,2))
