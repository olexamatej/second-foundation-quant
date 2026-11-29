import json,numpy as np,pandas as pd,glob
D=pd.read_pickle('research/sf_re_re5/D.pkl')
rows={};spr={}
for f in ['/tmp/sfm/pnl.jsonl','runs/live/pnl.jsonl']:
    for l in open(f):
        d=json.loads(l)
        if d.get('voided_by'): continue
        rows[d['day']]=(d.get('logged_utc',''),d)
H=[]
for day,(_,d) in rows.items():
    agg={}
    for h in d.get('hours') or []:
        k=int(h['hour']); a=agg.setdefault(k,{'net':0.,'pnl':0.,'sp':h['realised']-h['da']})
        a['net']+=(1 if h['side']=='buy' else -1)*h['filled']; a['pnl']+=h['pnl']
    for k,a in agg.items(): H.append(dict(day=pd.Timestamp(day),h=k,**a))
H=pd.DataFrame(H)
sh=pd.concat([pd.read_json(f,lines=True) for f in ['/tmp/sfm/v2rb_shat.jsonl','runs/live/v2rb_shat.jsonl']])
sh['t']=pd.to_datetime(sh.delivery_utc,utc=True); sh=sh.drop_duplicates('t',keep='last')
sh['day']=sh.t.dt.tz_localize(None).dt.floor('D'); sh['h']=sh.t.dt.hour
H=H.merge(sh[['day','h','s_hat']],on=['day','h'],how='left')
# daily level: teams.json (full 24h) else mean of our traded-hour spreads
lv=D.lvl.copy(); ext=H.groupby('day').sp.mean(); lv=lv.combine_first(ext).sort_index()
tr10=lv.shift(2).rolling(10,min_periods=5).mean(); tr20=lv.shift(2).rolling(20,min_periods=10).mean()
am=sh.assign(a=sh.s_hat.abs()).groupby('day').a.mean()
H['tr10']=H.day.map(tr10); H['tr20']=H.day.map(tr20); H['am']=H.day.map(am)
L=H[H.day>='2025-07-31'].copy()
print('live 60MW days',L.day.nunique(),L.day.min().date(),L.day.max().date(),'Ŝ coverage',L.s_hat.notna().mean().round(2),'am q50',am[am.index>='2025-07-31'].median().round(2))
K0=0.0195; cap=60
def q(s): return np.clip(s/(2*K0),-cap,cap)
def daily(x): return pd.Series(np.asarray(x,float),index=L.index).groupby(L.day).sum()
base=daily(L.pnl)
def rep(name,dd):
    dd=dd.reindex(base.index).fillna(0); ex=dd.drop(dd.sort_values().index[-5:]).sum()
    t=dd.mean()/dd.std()*len(dd)**.5 if dd.std()>0 else 0
    print(f"{name:12s} Δ{dd.sum()/1e3:8.0f}k t{t:6.2f} exTop5 {ex/1e3:7.0f}k | 07-31..10-29 {dd[:'2025-10-29'].sum()/1e3:6.0f}k  10-30+ {dd['2025-10-30':].sum()/1e3:6.0f}k")
print(f"base total {base.sum()/1e3:.0f}k over {len(base)} d ({base.mean()/1e3:.2f}k/d)")
ok=L.s_hat.notna()
for N in (10,20):
    tr=L[f'tr{N}']; against=ok&tr.notna()&(np.sign(L.s_hat)!=np.sign(tr))
    for f in (0.5,0):
        rep(f'ag{N}_{f}',daily(np.where(against,(f-1)*L.pnl,0)))
weak=L.am<12.65
for f in (0.5,0): rep(f'wk_{f}',daily(np.where(weak,(f-1)*L.pnl,0)))
# lean proxies: Δposition × spread (no impact)
for nm,cond,k,N in [('ln10_0.5','agree',0.5,10),('ln10_0.25','agree',0.25,10),('lv10_0.5','all',0.5,10),('lw10_0.5','weak',0.5,10),('lw10_1','weak',1,10)]:
    tr=L[f'tr{N}'].fillna(0); s=L.s_hat.fillna(0)
    c={'agree':np.sign(s)==np.sign(tr),'all':np.ones(len(L),bool),'weak':weak.values}[cond]
    dq=np.where(c&ok,q(s+k*tr)-q(s),0)
    rep(nm+'*',daily(dq*L.sp))
print('* lean proxies use only hours we traded (spread known) and linear q=Ŝ/2K0 capped 60, no impact')
