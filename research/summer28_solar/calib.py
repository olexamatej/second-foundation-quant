import numpy as np, pandas as pd, warnings; warnings.filterwarnings('ignore')
D=pd.read_parquet('/tmp/ss28/work/all_sig.parquet').sort_values('t').reset_index(drop=True)
live=D['round']!='arch'
D['src']=np.where(live,'live','arch')
# clear-sky proxy: trailing 21-day max of dav at same hour (gate-known: dav of D-1.. are pre-gate forecasts)
D['csk']=D.groupby(['src','h']).solar_dav.transform(lambda s: s.shift(1).rolling(21,min_periods=7).max())
D['cf']=np.where(D.csk>200, D.solar_dav/D.csk, np.nan)
# trailing per-hour means (21d EWMA hl 5d over prior days) of spread and serr -> what the bot's hourly bias roughly knows
def ew(s): return s.shift(1).ewm(halflife=5,min_periods=7).mean()
D['spr_bias']=D.groupby(['src','h']).spread.transform(ew)
D['serr_bias']=D.groupby(['src','h']).serr.transform(ew)
D['dav_ew']=D.groupby(['src','h']).solar_dav.transform(ew)
D['summer']=D.m.between(4,9)
S=D[D.summer&(D.solar_dav>100)&D.h.between(4,19)]
# per-hour linear calibration serr = a_h + b_h*dav  fit on train set
def fit_cal(tr):
    co={}
    for h,g in tr.groupby('h'):
        ok=g.serr.notna()&g.solar_dav.notna()
        if ok.sum()<50: continue
        co[h]=np.polyfit(g.solar_dav[ok],g.serr[ok],1)
    return co
def apply(g,co):
    return np.array([np.polyval(co[h],x) if h in co else np.nan for h,x in zip(g.h,g.solar_dav)])
rows=[]
for test,trmask in [(2023,(D.src=='arch')&(D.y==2024)),(2024,(D.src=='arch')&(D.y==2023)),(2025,(D.src=='arch')),(2026,(D.src=='live')&(D.y==2025)),(2027,(D.src=='live')&D.y.isin([2025,2026])),
                    (2026.1,(D.src=='live')&(D.y==2025)|(D.src=='arch')),(2027.1,(D.src=='live')&D.y.isin([2025,2026])|(D.src=='arch'))]:
    ty=int(test); src='arch' if ty<2025 else 'live'
    co=fit_cal(S[trmask.reindex(S.index)]); g=S[(S.src==src)&(S.y==ty)].copy()
    g['cal']=apply(g,co)
    # incremental: day-specific deviation of calibrated error vs its trailing hourly mean
    g2=g.dropna(subset=['cal','spread','spr_bias'])
    # trailing mean of cal by hour within this set (approx: use b_h*(dav - dav_ew))
    b=np.array([co[h][0] if h in co else np.nan for h in g2.h])
    inc=b*(g2.solar_dav-g2.dav_ew)
    r=dict(test=test,n=len(g2),mae_dav=round(g2.serr.abs().mean()),mae_cal=round((g2.serr-g2.cal).abs().mean()),
           c_err=round(np.corrcoef(g2.cal,g2.serr)[0,1],3),c_spr=round(np.corrcoef(g2.cal,g2.spread)[0,1],3),
           c_inc_sprres=round(np.corrcoef(inc,g2.spread-g2.spr_bias)[0,1],3),
           c_inc_errres=round(np.corrcoef(inc,g2.serr-g2.serr_bias)[0,1],3),
           sd_inc=round(inc.std()), slope_inc=round(np.polyfit(inc,g2.spread-g2.spr_bias,1)[0],4))
    rows.append(r)
print(pd.DataFrame(rows).to_string())
# show slopes b_h for live 2025-27 and arch
for nm,m in [('arch',D.src=='arch'),('live25-27',(D.src=='live')&(D.y<=2027))]:
    co=fit_cal(S[m.reindex(S.index)]); print(nm, {h:(round(v[0],3),round(v[1])) for h,v in co.items()})
D.to_parquet('/tmp/ss28/work/all_sig2.parquet')
