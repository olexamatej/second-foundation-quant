"""R2V1: paired live re-clear of cons-m, tilt3, C6 conf-size, F20 (and combos) on R2 (2025-07-31+) curves.

Method = research/sf_r2_tl/live_reclear.py (re6): per hour with our logged book and logged Ŝ, strip our orders from the
released curve, infer d̂ from the logged ladder (A or H13 shape), rebuild the H13 ladder on Ŝ_variant and re-clear.
pnl = net·(realised − K·(net − net_act) − DA'), K = 0.0195. Baseline = H13 ladder on logged Ŝ (= live book).
Caps 60 and 180 (180: same stripped curve, same d̂, ladder cap 180).
Ŝ components come from research/sf_uncrowded/out/S_all.parquet (same panel as sf_uncrowded/sf_conf_size):
  cons = rest+ov+drift = 2·(base − V1);  sstr = 2·(V3 − base).  Variant Ŝ = Ŝ_log + (component change).
Curves: research/live_impact/cache/curves_*.json (to 2026-04-07). Logs: /tmp/sfm + runs/live pnl.jsonl, v2rb_shat.jsonl.
Output: /tmp/r2v_R2V1/hourly.csv
"""
import glob, json, sys
from multiprocessing import Pool
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from bot._v2_backtest import clear_book  # noqa: E402

K0, LO, HI, KR = 0.0195, -500.0, 4000.0, 0.0195
OUT = Path('/tmp/r2v_R2V1'); OUT.mkdir(exist_ok=True)


def ladder(s, d, cap, n=10, weak=13.0, m=1.0, mcap=1.0, f20=False):
    if not (np.isfinite(s) and np.isfinite(d)) or s == 0: return []
    q = min(cap * mcap, m * abs(s) / (2 * K0)); sgn = 1.0 if s > 0 else -1.0; side = 'buy' if s > 0 else 'sell'
    def tr(qq, nn, off):
        mm = max(1, min(nn, int(qq // 1.0))); vol = np.floor(qq / mm * 1000) / 1000
        if vol <= 0: return []
        return [(side, round(float(min(HI, max(LO, d + sgn * (abs(s) - 2 * K0 * (i - 0.5) * qq / mm + off)))), 2), float(vol)) for i in range(1, mm + 1)]
    if f20 and abs(s) >= 20: return tr(q, 10, 20.0)
    off = 10.0 if abs(s) < weak else 20.0
    return tr(q * 0.5, 5, off) + tr(q * 0.5, 5, 0.0)


def strip(p, S, D, orders):
    S2, D2 = S.copy(), D.copy()
    for side, lim, v in orders:
        if side == 'buy': D2 = D2 - np.where(p <= lim + 1e-6, v, 0.0)
        else: S2 = S2 - np.where(p >= lim - 1e-6, v, 0.0)
    return np.maximum(S2, 0), np.maximum(D2, 0)


def variants(s, cons, sstr, c6on, dlong, tr7):
    """name -> (Ŝ, ladder kwargs)."""
    disagree = np.isfinite(sstr) and sstr != 0 and np.sign(sstr) != np.sign(s)
    c6 = bool(disagree and c6on)
    cn = cons if np.isfinite(cons) else 0.0
    V = {'base': (s, {})}
    for m in (0.25, 0.5, 0.75): V[f'cons{int(m*100)}'] = (s - (1 - m) * cn, {})
    V['tilt3'] = (s + 3, {})
    V['tilt3_dl'] = (s + 3 * dlong, {})          # gate-legal: day mean logged Ŝ > 0
    V['tilt3_tr7'] = (s + 3 * tr7, {})           # gate-legal: trailing 7d mean spread (D-8..D-2) > 0
    V['C6q'] = (s, dict(m=0.5 if c6 else 1.0))   # sf_conf_size form: q = min(cap, m|Ŝ|/2K)
    V['C6c'] = (s, dict(mcap=0.5 if c6 else 1.0))  # m on the cap (binds at 180)
    V['F20'] = (s, dict(f20=True))
    V['cons50+F20'] = (s - 0.5 * cn, dict(f20=True))
    V['cons50+C6c'] = (s - 0.5 * cn, dict(mcap=0.5 if c6 else 1.0))
    V['F20+C6c'] = (s, dict(f20=True, mcap=0.5 if c6 else 1.0))
    V['tilt3+F20'] = (s + 3, dict(f20=True))
    V['cons50+tilt3'] = (s - 0.5 * cn + 3, {})
    return V, int(c6), int(disagree)


G = {}


def init(g): G.update(g)


def do_day(f):
    c = json.load(open(f)); dinfo = c['days'][0]; lg = G['L'].get(dinfo['source_round_id'])
    if not lg: return []
    day = pd.Timestamp(dinfo['delivery_day'], tz='UTC')
    byh = {}
    for h in lg['hours']: byh.setdefault(int(h['hour']), []).append(h)
    cap_log = 60.0 if max((sum(x['mw'] for x in v) for v in byh.values()), default=0) > 20.5 else 20.0
    if cap_log < 60: return []
    dl = G['dlong'].get(day, 0.0); tr7 = G['tr7'].get(day, 0.0); c6on = G['c6on'].get(day, False)
    rows = []
    for pr in c['products']:
        t = pd.Timestamp(pr['delivery_start']); hr = t.hour; s = G['SH'].get(t); obs = byh.get(hr, [])
        if s is None or not obs: continue
        orders = [(o['side'], float(o['price']), float(o['mw'])) for o in obs]
        if (orders[0][0] == 'buy') != (s > 0): continue
        d = None
        for wk in (13.0, 0.0):
            b0 = ladder(s, 0.0, 60.0, weak=wk)
            if len(b0) != len(orders): continue
            dd = np.array(sorted(o[1] for o in orders)) - np.array(sorted(o[1] for o in b0))
            if np.ptp(dd) <= 0.05: d = float(np.median(dd)); break
        if d is None: continue
        p = np.asarray(pr['price_eur_mwh'], float); S = np.asarray(pr['cumulative_supply_mw'], float); D = np.asarray(pr['cumulative_demand_mw'], float)
        Sb, Db = strip(p, S, D, orders)
        real = obs[0]['realised']
        _, pa, fa = clear_book(p, Sb, Db, orders)
        net_act = sum(f if o[0] == 'buy' else -f for o, f in zip(orders, fa))
        cons, sstr = G['cons'].get(t, np.nan), G['sstr'].get(t, np.nan)
        V, c6, dis = variants(s, cons, sstr, c6on, dl, tr7)
        rec = dict(day=str(day.date()), h=hr, s=s, cons=cons, sstr=sstr, c6=c6, dis=dis, real=real, da=obs[0]['da'],
                   pnl_log=sum(o['pnl'] for o in obs), pnl_act=net_act * (real - pa), net_act=net_act)
        cache = {}
        for name, (sv, kw) in V.items():
            for cap in (60.0, 180.0):
                key = (round(sv, 9), tuple(sorted(kw.items())), cap)
                if key not in cache:
                    bk = ladder(sv, d, cap, **kw)
                    if bk:
                        _, pb, fb = clear_book(p, Sb, Db, bk); net = sum(f if o[0] == 'buy' else -f for o, f in zip(bk, fb))
                    else:
                        pb, net = pa, 0.0
                    cache[key] = (net * ((real - KR * (net - net_act)) - pb), net)
                rec[f'{name}|{int(cap)}'], rec[f'{name}|{int(cap)}|net'] = cache[key]
        rows.append(rec)
    return rows


def main():
    L = {}
    for f in ['/tmp/sfm/pnl.jsonl', str(ROOT / 'runs/live/pnl.jsonl')]:
        for line in open(f):
            r = json.loads(line)
            if not r.get('voided_by'): L[r['round']] = r
    SH = {}
    for f in ['/tmp/sfm/v2rb_shat.jsonl', str(ROOT / 'runs/live/v2rb_shat.jsonl')]:
        for line in open(f):
            r = json.loads(line); SH[pd.Timestamp(r['delivery_utc'])] = r['s_hat']
    P = pd.read_parquet(ROOT / 'research/sf_uncrowded/out/S_all.parquet').reset_index()
    P['t'] = pd.to_datetime(P.delivery_utc, utc=True)
    cons = dict(zip(P.t, 2 * (P['base'] - P['V1 cons50'])))
    sstr = dict(zip(P.t, 2 * (P['V3 str150'] - P['base'])))
    # logged per-hour spreads (traded hours) for gate-legal trailing features
    H = []
    for r in L.values():
        for h in r['hours']:
            t = pd.Timestamp(r['day'], tz='UTC') + pd.Timedelta(hours=int(h['hour']))
            H.append((t, h['realised'] - h['da']))
    H = pd.DataFrame(H, columns=['t', 'spread']).drop_duplicates('t').set_index('t').sort_index()
    H['s'] = H.index.map(SH); H['sstr'] = H.index.map(sstr); H['day'] = H.index.floor('D')
    H['dis'] = (np.sign(H.sstr) != np.sign(H.s)) & H.sstr.notna() & (H.sstr != 0)
    H['edge'] = np.sign(H.s) * H.spread
    daysp = H.groupby('day').spread.mean()
    dise = H[H.dis].groupby('day').edge.agg(['sum', 'count'])
    shd = pd.Series(SH); shd.index = pd.DatetimeIndex(shd.index); shday = shd.groupby(shd.index.floor('D')).mean()
    days = pd.date_range('2025-07-31', '2026-04-30', tz='UTC')
    c6on, tr7, dlong = {}, {}, {}
    for day in days:
        w = dise[(dise.index >= day - pd.Timedelta(days=29)) & (dise.index <= day - pd.Timedelta(days=2))]
        c6on[day] = bool(w['count'].sum() >= 10 and w['sum'].sum() / w['count'].sum() < 1.8)
        x = daysp[(daysp.index >= day - pd.Timedelta(days=8)) & (daysp.index <= day - pd.Timedelta(days=2))]
        tr7[day] = float(x.mean() > 0) if len(x) else 0.0
        dlong[day] = float(shday.get(day, 0.0) > 0)
    files = [f for f in sorted(glob.glob(str(ROOT / 'research/live_impact/cache/curves_202*.json'))) if Path(f).stem[7:] >= '2025-07-31']
    g = dict(L=L, SH=SH, cons=cons, sstr=sstr, c6on=c6on, tr7=tr7, dlong=dlong)
    with Pool(12, initializer=init, initargs=(g,)) as pool:
        rows = [r for rr in pool.map(do_day, files, chunksize=4) for r in rr]
    R = pd.DataFrame(rows); R.to_csv(OUT / 'hourly.csv', index=False)
    print('hours', len(R), 'days', R.day.nunique(), R.day.min(), R.day.max())
    print('check corr(pnl_act,pnl_log)', round(R[['pnl_act', 'pnl_log']].corr().iloc[0, 1], 4), 'sum act/log/base60', round(R.pnl_act.sum()), round(R.pnl_log.sum()), round(R['base|60'].sum()))
    print('c6on share days', np.mean([c6on[d] for d in days]), 'tr7', np.mean([tr7[d] for d in days]), 'dlong', np.mean([dlong[d] for d in days]))


if __name__ == '__main__':
    main()
