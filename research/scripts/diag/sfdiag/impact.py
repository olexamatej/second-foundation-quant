import json, numpy as np
c=json.load(open('runs/live/diag/curves_r0.json')); r=json.load(open('runs/live/diag/results_r0.json'))
DA={int(p['delivery_utc'][11:13]):p['day_ahead_price_eur_mwh'] for p in r['prices']}
SP={int(p['delivery_utc'][11:13]):p['spread_eur_mwh'] for p in r['prices']}
def clear(P,S,D):
    for i in range(len(P)):
        if S[i]>=D[i]:
            return P[i],i
    return None,None
for p in c['products']:
    hr=int(p['delivery_start'][11:13])
    P=np.array(p['price_eur_mwh']);S=np.array(p['cumulative_supply_mw']);D=np.array(p['cumulative_demand_mw'])
    pc,i=clear(P,S,D)
    res=[]
    for dm in (-40,-20,20,40):
        q,_=clear(P,S,D+dm); res.append(q-pc)
    # slope from supply curve near clearing: price diff/MW for next steps
    print(f"{hr:02d} curveclear={pc:.3f} DA={DA[hr]:.3f} vol={min(S[i],D[i]):.0f} dP(dem -40,-20,+20,+40)={[round(x,3) for x in res]}")
