"""sf_leaders_q1 candidates on the leaders60 gate engine (550 d, DA-curve re-clear + realised self-impact k 0.0195, 60 MW,
10 orders, v2rs book on recorded Ŝ; base = 7.89M). Copied from sf_re_re7/bt_re7.py; only adjust() differs: day-level
gate-legal tilt from feat.py (ld<k>: +k·loadz, nl<k>: +k·netloadz, we<c>: +c on Sat/Sun).
Usage: bt_q1.py base ld2 we-2 ...  -> research/sf_leaders_q1/out/<v>_60.csv (gitignored? small csv)"""
import sys, json, time, glob
from multiprocessing import Pool
from pathlib import Path
import numpy as np, pandas as pd
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT)); sys.path.insert(0,str(ROOT/'research/sizing')); sys.path.insert(0,str(ROOT/'research/crowd180')); sys.path.insert(0,str(Path(__file__).parent))
from bt import v2rs  # research/crowd180/bt.py, the v2rs book used by leaders60/bt.py base
from bot import backtest as bk
from bot._v1_backtest import load_curves
from bot._v2_backtest import clear_book

import feat
_D=None
def adjust(rec,px,name):
    global _D
    if _D is None: _D=feat.standardized(feat.day_feats(feat.hist_hourly()))
    s=rec.s_hat.to_numpy().copy()
    days=pd.DatetimeIndex(rec.delivery_utc).floor('D')
    return s+feat.tilt(name,days,_D)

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
            s=getattr(r,'s_'+name.replace('.','p').replace('-','m'))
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
    for v in variants: rec['s_'+v.replace('.','p').replace('-','m')]=adjust(rec,px,v)
    curves=load_curves(arch); curves={t:curves[t] for t in rec.delivery_utc if t in curves}
    out=ROOT/'research/sf_leaders_q1/out'; out.mkdir(exist_ok=True)
    with Pool(7,initializer=init,initargs=(rec,px,curves,0.0195)) as pool:
        for name,lim,d in pool.imap_unordered(settle,[(v,60.0,10) for v in variants]):
            d.to_csv(out/f'{name}_60.csv',index=False); print(json.dumps({'v':name,'days':len(d),'all':round(d.pnl.sum())}),flush=True)
