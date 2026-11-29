"""History (550 d, 60 MW) gate engine for long-tilt candidates on books A and H13.
Same engine as research/sf_re_re7/bt_re7.py (leaders60 re-clear + self-impact kreal 0.0195).
Ŝ variants (all gate-legal: features use spreads of days <= D-2 only):
  base          recorded Ŝ
  tilt<x>       Ŝ + x all hours
  ev<x>         Ŝ + x in 17..23 UTC
  c2e3          Ŝ + 2 + 3·[h>=17]
  rs3           ev3 and −3 in 10..16 (7 h each → net 0)
  rs3w          ev3 and −21/11 in 06..16 (net 0, wider midday)
  hb10_3        re3: Ŝ + 3·HB[h]·sign(EWMA_hl10 of daily (mean06-16 − mean20-23))
  gt3 / gev3    tilt3 / ev3 only when trailing-20-day evening (17-23) mean spread > 0 (days D-21..D-2)
Book: A = crowd180 v2rs (live pre-H13), H13 = research/sf60_fills/books.py 'H13' (live since 2026-01-26).
Usage: .venv/bin/python -I research/sf_r2_tl/bt_hist.py
"""
import sys, json, time, glob
from multiprocessing import Pool
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / 'research/crowd180')); sys.path.insert(0, str(ROOT / 'research/sf60_fills'))
from bt import v2rs
import books
from bot import backtest as bk
from bot._v1_backtest import load_curves
from bot._v2_backtest import clear_book

VARIANTS = ['base', 'tilt3', 'tilt1.5', 'tilt6', 'ev3', 'ev1.5', 'c2e3', 'rs3', 'rs3w', 'hb10_3', 'gt3', 'gev3']
HB = np.zeros(24); HB[6:17] = 1.0; HB[20:24] = -1.0


def day_feats(px_df, days):
    p = px_df[px_df.spread.notna()].copy()
    p['day'] = p.delivery_utc.dt.floor('D'); p['h'] = p.delivery_utc.dt.hour
    full = p.groupby('day').size() >= 20
    ev = p[p.h >= 17].groupby('day').spread.mean()[full]
    blk = (p[p.h.between(6, 16)].groupby('day').spread.mean() - p[p.h >= 20].groupby('day').spread.mean())[full]
    F = {}
    for d in days:
        e = ev[ev.index <= d - pd.Timedelta(days=2)].iloc[-20:]
        b = blk[blk.index <= d - pd.Timedelta(days=2)].iloc[-240:]
        f = {'ev20': float(e.mean()) if len(e) >= 10 else np.nan}
        if len(b) >= 10:
            age = ((d - b.index) / pd.Timedelta(days=1)).to_numpy(float); w = 0.5 ** (age / 10)
            f['hb10'] = float(np.sum(w * b.to_numpy()) / w.sum())
        else:
            f['hb10'] = np.nan
        F[d] = f
    return F


def adjust(s, h, f, name):
    if name == 'base': return s
    if name == 'c2e3': return s + 2 + 3 * (h >= 17)
    if name == 'rs3': return s + 3 * (h >= 17) - 3 * ((h >= 10) & (h <= 16))
    if name == 'rs3w': return s + 3 * (h >= 17) - (21 / 11) * ((h >= 6) & (h <= 16))
    if name == 'hb10_3': return s + 3 * HB[h] * np.nan_to_num(np.sign(f['hb10']))
    if name == 'gt3': return s + 3 * (f['ev20'] > 0)
    if name == 'gev3': return s + 3 * (h >= 17) * (f['ev20'] > 0)
    if name.startswith('tilt'): return s + float(name[4:])
    if name.startswith('ev'): return s + float(name[2:]) * (h >= 17)
    raise ValueError(name)


G = {}
def init(rec, px, curves): G.update(rec=rec, px=px, curves=curves)

def settle(job):
    name, bname = job; rec, px, curves = G['rec'], G['px'], G['curves']
    out = []
    for day, g in rec.groupby('day', sort=True):
        pnl = mwh = 0.
        for r in g.itertuples(index=False):
            t = r.delivery_utc; cv = curves.get(t)
            if cv is None or t not in px.index: continue
            pr = px.loc[t]
            if not np.isfinite(pr['realised']): continue
            s = getattr(r, 's_' + name.replace('.', 'p'))
            if not np.isfinite(s): s = r.s_hat
            d = r.d_hat + r.shift
            ob = v2rs(s, d, 60.0, 10, -500.0, 4000.0) if bname == 'A' else books.book(bname, s, d, 60.0, 10)
            if not ob: continue
            base, p, fills = clear_book(*cv, ob)
            net = sum(f if sd == 'buy' else -f for (sd, _, _), f in zip(ob, fills))
            pnl += net * ((pr['realised'] - 0.0195 * net) - (pr['da'] + (p - base))); mwh += abs(net)
        out.append({'day': day, 'pnl': pnl, 'mwh': mwh})
    return name, bname, pd.DataFrame(out)


if __name__ == '__main__':
    rec = pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(str(ROOT / 'runs/research/sizing/rec_*.parquet')))], ignore_index=True)
    rec = rec.drop_duplicates('delivery_utc').sort_values('delivery_utc', ignore_index=True)
    arch = bk.newest_archive(bk.DEFAULT_HISTORY); prices = bk.load_prices(arch); px = prices.set_index('delivery_utc')
    days = sorted(set(rec.delivery_utc.dt.floor('D')))
    F = day_feats(prices, days)
    h = rec.delivery_utc.dt.hour.to_numpy(); dd = rec.delivery_utc.dt.floor('D')
    ev20 = dd.map(lambda d: F[d]['ev20']).to_numpy(); hb10 = dd.map(lambda d: F[d]['hb10']).to_numpy()
    f = {'ev20': ev20, 'hb10': hb10}
    for v in VARIANTS: rec['s_' + v.replace('.', 'p')] = adjust(rec.s_hat.to_numpy().copy(), h, f, v)
    print('gate-on share (ev20>0):', round(float(np.nanmean(ev20 > 0)), 3), flush=True)
    curves = load_curves(arch); curves = {t: curves[t] for t in rec.delivery_utc if t in curves}
    out = Path(__file__).resolve().parent / 'out'; out.mkdir(exist_ok=True)
    jobs = [(v, b) for b in ('A', 'H13') for v in VARIANTS]
    t0 = time.time()
    with Pool(10, initializer=init, initargs=(rec, px, curves)) as pool:
        for name, b, d in pool.imap_unordered(settle, jobs):
            d.to_csv(out / f'hist_{b}_{name}.csv', index=False)
            print(json.dumps({'book': b, 'v': name, 'days': len(d), 'all': round(d.pnl.sum()), 's': round(time.time() - t0)}), flush=True)
