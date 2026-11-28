import pandas as pd, glob, numpy as np, json
h=pd.read_parquet(sorted(glob.glob('data/history/bf*/day_ahead_curves/*'))[-1])
dgrid={}
for t,g in h.groupby(h.delivery_utc.dt.hour):
    dgrid[t]=set(np.round(g.price_eur_mwh.values,4))
c=json.load(open('runs/live/diag/curves_r0.json'))
out={}
for p in c['products']:
    hr=int(p['delivery_start'][11:13])
    P=np.array(p['price_eur_mwh']);S=np.array(p['cumulative_supply_mw']);D=np.array(p['cumulative_demand_mw'])
    dS=np.diff(np.r_[0,S]); dD=D-np.r_[D[1:],0]
    isint=lambda v: abs(v-round(v))<0.0021 and round(v)>0
    d=[(round(float(P[i]),4),round(float(dD[i]),3)) for i in range(len(P)-1) if dD[i]>1e-6 and round(P[i],4) not in dgrid[hr] and isint(dD[i])]
    s=[(round(float(P[i]),4),round(float(dS[i]),3)) for i in range(len(P)) if dS[i]>1e-6 and isint(dS[i]) and (P[i]<=-20 or (round(P[i],2)==round(P[i],4) and round(P[i],1)!=round(P[i],4)) or round(dS[i]) in (1,20) )]
    out[hr]=dict(D=d,S=s,D1200=float(D[-1]),S500=float(S[0]))
    print(f"{hr:02d} D@cap={D[-1]:.1f} S@floor={S[0]:.1f}\n   buys {d}\n   sells? {s}")
json.dump(out,open('/tmp/sfdiag/steps.json','w'))
