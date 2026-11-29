import json,numpy as np,pandas as pd
T=json.load(open('/tmp/sfm/teams.json'))
us=T['our_team']['team_id']; names={t['team_id']:t['team_name'] for t in T['teams']}
top=[t['team_id'] for t in sorted(T['teams'],key=lambda t:-t['overall_pnl_eur']) if not t['is_us']][:4]
R=[]
for x in T['daily']:
    p=x['published_pnl_eur']
    R.append(dict(d=pd.Timestamp(x['day']),cap=x['cap_mw'],us=p.get(us,np.nan),L=np.nanmean([p.get(k,np.nan) for k in top]),
      A=p.get(top[0],np.nan),G=p.get(top[1],np.nan),fb=x['full_buy_eur'],hb=x['hourly_bias_eur'],orc=x['oracle_eur'],reg=x['regime'],drv=x['dominant_driver'],strat=x.get('strategy')))
D=pd.DataFrame(R).set_index('d')
D['lvl']=D.fb/D.cap/24  # mean spread EUR/MWh
D['vol']=D.orc/D.cap/24 # mean |spread|
# gate-legal trailing: days <= D-2
for n in (10,20): D[f'tr{n}']=D.lvl.shift(2).rolling(n,min_periods=n//2).mean()
D['vol_tr10']=D.vol.shift(2).rolling(10,min_periods=5).mean()
s=pd.read_json('/tmp/sfm/v2rb_shat.jsonl',lines=True);s['t']=pd.to_datetime(s.delivery_utc,utc=True)
s=s.drop_duplicates('t',keep='last');s['d']=s.t.dt.tz_localize(None).dt.floor('D')
D['sh']=s.groupby('d').s_hat.mean(); D['ash']=s.assign(a=s.s_hat.abs()).groupby('d').a.mean()
D['wk']=np.where(D.index.day_of_week>=5,'weekend','weekday')
D['gap']=D.us-D.L
D.to_pickle('D.pkl')
def tt(x):
    x=x.dropna(); return x.mean()/x.std()*np.sqrt(len(x)) if len(x)>2 else np.nan
def tab(sub,col,label):
    rows=[]
    for k,g in sub.groupby(col,observed=True):
        rows.append(dict(scen=f'{label}={k}',n=len(g),us=g.us.mean()/1e3,lead=g.L.mean()/1e3,AL=g.A.mean()/1e3,gex=g.G.mean()/1e3,gap=g.gap.mean()/1e3,gap_sum=g.gap.sum()/1e3,t=tt(g.gap),fb=g.lvl.mean()))
    return rows
def scen(sub):
    sub=sub.copy()
    sub['trend']=sub.reg.map({'one_sided_buy':'up','one_sided_sell':'down','mixed':'mixed'})
    sub['reg10']=np.sign(sub.tr10).map({1:'+',-1:'-'}); sub['reg20']=np.sign(sub.tr20).map({1:'+',-1:'-'})
    sub['volq']=pd.qcut(sub.vol,2,labels=['lowvol','highvol'])
    sub['volgate']=pd.qcut(sub.vol_tr10,2,labels=['lowvol','highvol'])
    sub['shs']=pd.qcut(sub.ash,2,labels=['weak','strong'])
    sub['agree10']=np.where(sub.sh.isna()|sub.tr10.isna(),'nan',np.where(np.sign(sub.sh)==np.sign(sub.tr10),'with','against'))
    sub['agree20']=np.where(sub.sh.isna()|sub.tr20.isna(),'nan',np.where(np.sign(sub.sh)==np.sign(sub.tr20),'with','against'))
    sub['shsign']=np.sign(sub.sh).map({1:'long',-1:'short'})
    sub['shright']=np.where(sub.sh.isna(),'nan',np.where(np.sign(sub.sh)==np.sign(sub.lvl),'Ŝsign right','Ŝsign wrong'))
    rows=[dict(scen='ALL',n=len(sub),us=sub.us.mean()/1e3,lead=sub.L.mean()/1e3,AL=sub.A.mean()/1e3,gex=sub.G.mean()/1e3,gap=sub.gap.mean()/1e3,gap_sum=sub.gap.sum()/1e3,t=tt(sub.gap),fb=sub.lvl.mean())]
    for c,l in [('trend','trend'),('drv','driver'),('reg10','tr10'),('reg20','tr20'),('wk','wk'),('volq','vol(real)'),('volgate','vol(tr10)'),('shs','|Ŝ|'),('shsign','Ŝsign'),('agree10','Ŝvs tr10'),('agree20','Ŝvs tr20'),('shright','Ŝ vs real lvl')]:
        rows+=tab(sub[sub[c].notna()&(sub[c].astype(str)!='nan')],c,l)
    # cross: trend x agree10
    sub['tx']=sub.trend+'/'+sub.agree10.astype(str)
    rows+=tab(sub[sub.agree10.astype(str)!='nan'],'tx','trend/Ŝvs tr10')
    return pd.DataFrame(rows)
pd.set_option('display.width',220);pd.set_option('display.max_rows',200)
for nm,sub in [('60MW 07-31..10-29',D[D.cap==60]),('20MW (cap 20, Ŝ from 03-15)',D[(D.cap==20)])]:
    print('\n###',nm, 'leaders=',[names[k] for k in top]); print(scen(sub).round(2).to_string(index=False))
