import pandas as pd, numpy as np, json, re
d=pd.read_pickle('/tmp/sfk_la.pkl')
out=open('runs/live/bot.out').read().splitlines()
rows={};cur=None
for l in out:
    m=re.search(r'day=(\d{4}-\d\d-\d\d) .*?s (.*)',l)
    if m: cur=m.group(1); rows[cur]={'err':('without feeds' in l) or ('data: Game API' in l),'nofeed':'without feeds' in l,'nodata':'data: Game API' in l}; continue
    if cur is None: continue
    if l.startswith('hour shape:'):
        rows[cur]['shape']={int(a):float(b) for a,b in re.findall(r'(\d+):([+-][\d.]+)',l)}
    m=re.match(r'wind jump: z=([+-][\d.]+)',l)
    if m: rows[cur]['jz']=float(m.group(1))
    m=re.search(r'jlz=([+-][\d.]+).*b_v2=([+-][\d.na]+) b_arch=([+-][\d.na]+)',l)
    if m: rows[cur].update(jlz=float(m.group(1)),bv2=float(m.group(2)),barch=float(m.group(3)))
sh={}
for l in open('runs/live/shat_final.jsonl'):
    r=json.loads(l)
    for p,s,dh in zip(r['products'],r['s_hat'],r['d_hat']): sh[pd.Timestamp(p)]=(s,dh)
d['shat']=d.t.map(lambda t: sh.get(t,(np.nan,np.nan))[0])
def w(h): return 1.0 if h<12 else 0.5 if h<18 else 0.0
for k in ['jz','jlz','nofeed','nodata','err']:
    d[k]=d.day.map(lambda x: rows.get(x,{}).get(k,np.nan))
d['shape']=[rows.get(a,{}).get('shape',{}).get(h,np.nan) for a,h in zip(d.day,d.h)]
d['q_shape']=np.where(d.h>=6,2*d['shape'],0)
d['q_jump']=np.where(d.h<6,40*d.jz,80*d.jz*d.h.map(w))
d['q_tgt']=np.clip(0.025*d.shat/(2*0.0195),-180,180)
d['q_shat']=np.where(d.h<6,0,d.q_tgt-d.q_shape-d.q_jump)
dd=d[d.day>='2028-02-01'].copy()
print('coverage shat',dd.shat.notna().mean(),'jz',dd.jz.notna().mean())
import numpy.linalg as la
for era,g in dd.groupby('era'):
    g=g.dropna(subset=['q_tgt','q'])
    b=np.polyfit(g.q_tgt,g.q,1); print(era,'q~q_tgt slope',b.round(3),'corr',np.corrcoef(g.q_tgt,g.q)[0,1].round(2))
    # per-leg MW * spread proxy, scaled by slope
    s=b[0]
    nd=g.day.nunique()
    res={k:(s*g[k]*g.s).sum()/nd for k in ['q_shape','q_jump','q_shat']}
    res['tgt_all']=(s*g.q_tgt*g.s).sum()/nd; res['actual']=g.p.sum()/nd
    res['resid(MM core)']=res['actual']-res['tgt_all']
    print(era,{k:round(v) for k,v in res.items()})
# per-day table
day=dd.groupby('day').agg(p=('p','sum'),nofeed=('nofeed','first'),nodata=('nodata','first'),jz=('jz','first'),
   shape=('q_shape',lambda x:0), aq=('q',lambda x:x.abs().mean()))
for k in ['q_shape','q_jump','q_shat']:
    day[k]=dd.assign(v=dd[k]*dd.s).groupby('day').v.sum()*0.6
day['night']=dd[dd.h<6].groupby('day').p.sum(); day['mid1016']=dd[(dd.h>=10)&(dd.h<=16)].groupby('day').p.sum()
print(day.round(0).to_string())
print(day.groupby(day.index>='2028-02-15')[['p','q_shape','q_jump','q_shat','night','mid1016']].mean().round(0))
print('feed-less vs ok (post02-01):', day.groupby(day.nofeed.astype(bool)|day.nodata.astype(bool)).p.agg(['mean','count']).round(0))
dd.to_pickle('/tmp/sfk_la2.pkl')
