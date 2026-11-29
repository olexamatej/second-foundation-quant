import json,sys
import numpy as np
d=json.load(open(sys.argv[1]))
days=d['cumulative_series']['days']
us=d['cumulative_series']['us']
comp={r['day']:r['complete'] for r in d['daily']}
cap={r['day']:r['cap_mw'] for r in d['daily']}
rows=[('bahnaci.cz',us['daily'])]
for r in d['cumulative_series']['rivals']: rows.append((r['team_name'],r['daily']))
D=np.array(days)
i60=[i for i,x in enumerate(days) if cap.get(x)==60 and comp.get(x)]
i20=[i for i,x in enumerate(days) if cap.get(x)==20 and comp.get(x)]
i20s=[i for i in i20 if days[i]>='2025-04-01']
i0805=[i for i in i60 if days[i]>='2025-08-05']
print('n60',len(i60),days[i60[0]],days[i60[-1]],'n20',len(i20))
out=[]
for n,v in rows:
    v=np.array(v,float)
    tot=v.sum()
    p60=v[i60]; p20=v[i20]
    out.append((tot,n,p60.sum(),p60.mean()/60,p60.std()/60,p20.mean()/20,v[i20s].mean()/20,v[i0805].sum()))
out.sort(reverse=True)
print(f"{'team':24s} {'total':>9s} {'sum60':>9s} {'eur/MW/d60':>10s} {'sd':>6s} {'eur/MW/d20':>10s} {'20 apr+':>8s} {'od0805':>9s}")
for t in out[:14]: print(f"{t[1][:24]:24s} {t[0]:9.0f} {t[2]:9.0f} {t[3]:10.1f} {t[4]:6.0f} {t[5]:10.1f} {t[6]:8.1f} {t[7]:9.0f}")
