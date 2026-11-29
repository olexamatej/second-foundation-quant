"""re7 candidates on the leaders60 gate engine (550 d, re-clear + self-impact). Ŝ' precomputed per variant, gate-legal:
  base          recorded Ŝ
  ev<X>         Ŝ + X in 17..23 UTC (evening long offset)
  tilt<X>       Ŝ + X all hours
  shp<λ>        Ŝ' = mean_D(Ŝ) + λ(Ŝ − mean_D(Ŝ))  (flatten intraday shape; all Ŝ_D known at gate)
  rb<N>_<k>     Ŝ + k·mean(s − Ŝ) of same hour over last N settled days before gate (per-hour residual drift)
"""
import sys, json, time, glob
from multiprocessing import Pool
from pathlib import Path
import numpy as np, pandas as pd
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT)); sys.path.insert(0,str(ROOT/'research/sizing')); sys.path.insert(0,str(ROOT/'research/crowd180'))
from bt import v2rs  # research/crowd180/bt.py, the v2rs book used by leaders60/bt.py base
from bot import backtest as bk
from bot._v1_backtest import load_curves
from bot._v2_backtest import clear_book

def adjust(rec, px, name):
    s=rec.s_hat.to_numpy().copy(); h=rec.delivery_utc.dt.hour.to_numpy()
    if name=='base': return s
    if name.startswith('c'):
        a,b=name[1:].split('e'); return s+float(a)+float(b)*(h>=17)
    if name.startswith('ev'): return s+float(name[2:])*(h>=17)
    if name.startswith('tilt'): return s+float(name[4:])
    if name.startswith('shp'):
        lam=float(name[3:]); mu=rec.groupby('day').s_hat.transform('mean').to_numpy(); return mu+lam*(s-mu)
    if name.startswith('rb'):
        N,k=name[2:].split('_'); N=int(N); k=float(k)
        res=(px.reindex(rec.delivery_utc).spread.to_numpy()-s)
        df=pd.DataFrame({'day':rec.day.to_numpy(),'h':h,'res':res})
        piv=df.pivot_table(index='day',columns='h',values='res')
        # gate D-1 12:00: same hour of day D-1 known only for h<=10; use days D-2..D-N-1 for h>10, D-1..D-N for h<=10
        sh1=piv.shift(1).rolling(N,min_periods=3).mean(); sh2=piv.shift(2).rolling(N,min_periods=3).mean()
        adj=np.where(h<=10, sh1.stack().reindex(list(zip(df.day,df.h))).to_numpy(), sh2.stack().reindex(list(zip(df.day,df.h))).to_numpy())
        adj=np.nan_to_num(adj); return s+k*adj
    raise ValueError(name)

G={}
def init(rec,px,curves,kreal): G.update(rec=rec,px=px,curves=curves,kreal=kreal)
def settle(job):
    name,limit,n=job; rec,px,curves=G['rec'],G['px'],G['curves']
    out=[]
    for day,g in rec.groupby('day',sort=True):
        pnl=mwh=0.
        for r in g.itertuples(index=False):
            t=r.delivery_utc; cv=curves.get(t)
            if cv is None or t not in px.index: continue
            pr=px.loc[t]
            if not np.isfinite(pr['realised']): continue
            s=getattr(r,'s_'+name.replace('.','p'))
            if not np.isfinite(s): s=r.s_hat
            ob=v2rs(s,r.d_hat+r.shift,limit,n,-500.0,4000.0)
            if not ob: continue
            base,p,fills=clear_book(*cv,ob)
            net=sum(f if sd=='buy' else -f for (sd,_,_),f in zip(ob,fills))
            pnl+=net*((pr['realised']-G['kreal']*net)-(pr['da']+(p-base))); mwh+=abs(net)
        out.append({'day':day,'pnl':pnl,'mwh':mwh})
    return name,limit,pd.DataFrame(out)

if __name__=='__main__':
    variants=sys.argv[1:] or ['base']
    rec=pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(str(ROOT/'runs/research/sizing/rec_*.parquet')))],ignore_index=True)
    rec=rec.drop_duplicates('delivery_utc').sort_values('delivery_utc',ignore_index=True)
    arch=bk.newest_archive(bk.DEFAULT_HISTORY); prices=bk.load_prices(arch); px=prices.set_index('delivery_utc')
    for v in variants: rec['s_'+v.replace('.','p')]=adjust(rec,px,v)
    curves=load_curves(arch); curves={t:curves[t] for t in rec.delivery_utc if t in curves}
    out=ROOT/'research/sf_re_re7/out'; out.mkdir(exist_ok=True)
    with Pool(7,initializer=init,initargs=(rec,px,curves,0.0195)) as pool:
        for name,lim,d in pool.imap_unordered(settle,[(v,60.0,10) for v in variants]):
            d.to_csv(out/f'{name}_60.csv',index=False); print(json.dumps({'v':name,'days':len(d),'all':round(d.pnl.sum())}),flush=True)
