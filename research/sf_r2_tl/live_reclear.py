"""Live paired re-clear of Ŝ tilt candidates on released DA curves (method of research/sf_re_re6/reclear.py).
Per hour with a logged book of ours and a logged Ŝ: strip our orders from the curve (base curve = everyone else),
infer d̂ from the logged ladder (d̂ = median(logged limit − ladder(Ŝ, d=0))), rebuild the H13 ladder (live since
2026-01-26) on Ŝ and on Ŝ' = variant, re-clear both on the base curve, pnl = net·(realised' − DA'),
realised' = realised − kr·(net − net_logged). Cap per day = logged cap (20 MW until 07-30, 60 after).
Gate features (ev20, hb10) use full-day market spreads of days ≤ D−2 (/tmp/tl/mkt.jsonl from 2025-06-01).
Inputs: /tmp/tl/curves/*.json, /tmp/tl/mkt.jsonl, runs/live/pnl.jsonl + /tmp/sfm/pnl.jsonl, v2rb_shat (local + VM).
Output: out/live_hourly.csv (one row per hour, pnl per variant).
"""
import glob, json, sys
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(Path(__file__).resolve().parent))
from bot.impact import clear
from bot._v2_backtest import clear_book
from bt_hist import VARIANTS, adjust

K0, LO, HI = 0.0195, -500.0, 4000.0


def ladder(s, d, cap, n=10, weak=13.0):
    if not (np.isfinite(s) and np.isfinite(d)) or s == 0: return []
    q = min(cap, abs(s) / (2 * K0)); sgn = 1.0 if s > 0 else -1.0; side = 'buy' if s > 0 else 'sell'
    def tr(qq, nn, off):
        m = max(1, min(nn, int(qq // 1.0))); vol = np.floor(qq / m * 1000) / 1000
        if vol <= 0: return []
        return [(side, round(float(min(HI, max(LO, d + sgn * (abs(s) - 2 * K0 * (i - 0.5) * qq / m + off)))), 2), float(vol)) for i in range(1, m + 1)]
    off = 10.0 if abs(s) < weak else 20.0
    return tr(q * 0.5, 5, off) + tr(q * 0.5, 5, 0.0)


def strip(p, S, D, orders):
    S2, D2 = S.copy(), D.copy()
    for side, lim, v in orders:
        if side == 'buy': D2 = D2 - np.where(p <= lim + 1e-6, v, 0.0)
        else: S2 = S2 - np.where(p >= lim - 1e-6, v, 0.0)
    return np.maximum(S2, 0), np.maximum(D2, 0)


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
    m = pd.read_json('/tmp/tl/mkt.jsonl', lines=True); m['t'] = pd.to_datetime(m.delivery_start, utc=True)
    m = m.drop_duplicates('t'); m['day'] = m.t.dt.floor('D'); m['h'] = m.t.dt.hour
    full = m.groupby('day').size() == 24
    ev = m[m.h >= 17].groupby('day').spread_eur_mwh.mean()[full]
    blk = (m[m.h.between(6, 16)].groupby('day').spread_eur_mwh.mean() - m[m.h >= 20].groupby('day').spread_eur_mwh.mean())[full]
    REAL = dict(zip(m.t, m.settlement_price_eur_mwh))
    rows = []
    for f in sorted(glob.glob('/tmp/tl/curves/curves_202*.json')):
        c = json.load(open(f)); dinfo = c['days'][0]; lg = L.get(dinfo['source_round_id'])
        if not lg: continue
        day = pd.Timestamp(dinfo['delivery_day'], tz='UTC')
        e = ev[ev.index <= day - pd.Timedelta(days=2)].iloc[-20:]
        b = blk[blk.index <= day - pd.Timedelta(days=2)].iloc[-240:]
        ev20 = float(e.mean()) if len(e) >= 10 else np.nan
        hb10 = np.nan
        if len(b) >= 10:
            w = 0.5 ** (((day - b.index) / pd.Timedelta(days=1)).to_numpy(float) / 10); hb10 = float(np.sum(w * b.to_numpy()) / w.sum())
        byh = {}
        for h in lg['hours']: byh.setdefault(int(h['hour']), []).append(h)
        cap = 60.0 if max((sum(x['mw'] for x in v) for v in byh.values()), default=0) > 20.5 else 20.0
        for pr in c['products']:
            t = pd.Timestamp(pr['delivery_start']); hr = t.hour; s = SH.get(t); obs = byh.get(hr, [])
            if s is None or not obs: continue
            orders = [(o['side'], float(o['price']), float(o['mw'])) for o in obs]
            if (orders[0][0] == 'buy') != (s > 0): continue  # logged Ŝ not the one traded
            d = None
            for wk in (13.0, 0.0):  # logged book is H13 (from 2026-01-26) or A (before): match either
                b0 = ladder(s, 0.0, cap, weak=wk)
                if len(b0) != len(orders): continue
                dd = np.array(sorted(o[1] for o in orders)) - np.array(sorted(o[1] for o in b0))
                if np.ptp(dd) <= 0.05: d = float(np.median(dd)); break
            if d is None: continue  # ladder shape mismatch (other overlay changed the traded Ŝ)
            p = np.asarray(pr['price_eur_mwh'], float); S = np.asarray(pr['cumulative_supply_mw'], float); D = np.asarray(pr['cumulative_demand_mw'], float)
            Sb, Db = strip(p, S, D, orders)
            real = REAL.get(t, obs[0]['realised'])
            _, pa, fa = clear_book(p, Sb, Db, orders)
            net_act = sum(f if o[0] == 'buy' else -f for o, f in zip(orders, fa))
            rec = dict(day=str(day.date()), h=hr, cap=cap, s=s, real=real, da_log=obs[0]['da'], spread=real - obs[0]['da'],
                       pnl_log=sum(o['pnl'] for o in obs), pnl_act=net_act * (real - pa), ev20=ev20, hb10=hb10, net_act=net_act)
            fdict = {'ev20': ev20, 'hb10': hb10}
            for v in VARIANTS:
                sv = float(adjust(np.array([s]), np.array([hr]), fdict, v)[0])
                bk = ladder(sv, d, cap)
                if bk:
                    _, pb, fb = clear_book(p, Sb, Db, bk); net = sum(f if o[0] == 'buy' else -f for o, f in zip(bk, fb))
                else:
                    pb, net = pa, 0.0
                for kr in (0.0, 0.0195):
                    rec[f'{v}|{kr}'] = net * ((real - kr * (net - net_act)) - pb)
                rec[f'{v}|net'] = net
            rows.append(rec)
    out = Path(__file__).resolve().parent / 'out'; out.mkdir(exist_ok=True)
    R = pd.DataFrame(rows); R.to_csv(out / 'live_hourly.csv', index=False)
    print('hours', len(R), 'days', R.day.nunique(), R.day.min(), R.day.max())
    print('check: corr(pnl_act, pnl_log)', round(R[['pnl_act', 'pnl_log']].corr().iloc[0, 1], 4), 'sum act/log', round(R.pnl_act.sum()), round(R.pnl_log.sum()))


if __name__ == '__main__':
    main()
