"""H6: segment (night 00-05 UTC / weekend+holiday) recalibration of Ŝ, walk-forward, gate-legal.
Per segment: Ŝ_sub = a + b·Ŝ, ridge (λ on b toward 1, a toward 0) fit on all segment hours with delivery day < D (D-1 rows settle after gate:
we use only days <= D-2 to be safe). Shrink arm: Ŝ' = w·Ŝ + (1-w)·m, m = trailing-28-day segment mean spread (days <= D-2).
Writes out/hist_adj.parquet and out/live_adj.parquet (t -> variant Ŝ) and prints segment stats.
"""
import json, glob, numpy as np, pandas as pd
from pathlib import Path
import datetime as _dt
HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[1]
import sys; sys.path.insert(0, str(ROOT))
from bot import backtest as bk
_E = {2023: (4, 9), 2024: (3, 31), 2025: (4, 20)}  # Easter Sunday; DE national holidays hardcoded (no holidays pkg)
HOL = set()
for y, (m, d) in _E.items():
    e = _dt.date(y, m, d); HOL |= {e + _dt.timedelta(days=k) for k in (-2, 1, 39, 50)}
    HOL |= {_dt.date(y, 1, 1), _dt.date(y, 5, 1), _dt.date(y, 10, 3), _dt.date(y, 12, 25), _dt.date(y, 12, 26)}
def seg(t):
    d = t.tz_convert('UTC')
    wk = d.weekday() >= 5 or d.date() in HOL
    return np.where(wk, 'wkend', np.where(d.hour <= 5, 'night', 'other'))
def build(S, sp):
    df = pd.DataFrame({'s': S, 'y': sp}).dropna(); t = df.index
    df['day'] = t.floor('D'); df['seg'] = [('wkend' if (x.weekday() >= 5 or x.date() in HOL) else ('night' if x.hour <= 5 else 'other')) for x in t]
    return df
def walk(df, prior=None, lam=2000.0):
    """prior: df of earlier rows used as initial training (history for live)."""
    full = pd.concat([prior, df]) if prior is not None else df
    out = {k: pd.Series(np.nan, index=df.index) for k in ('cal', 'shr50', 'shr0', 'm28')}
    days = sorted(df.day.unique())
    for D in days:
        tr = full[full.day <= D - pd.Timedelta(days=2)]
        today = df[df.day == D]
        for sg, g in today.groupby('seg'):
            if sg == 'other':
                for k in out: out[k].loc[g.index] = g.s if k != 'm28' else np.nan
                continue
            h = tr[tr.seg == sg]
            if len(h) < 100:
                for k in out: out[k].loc[g.index] = g.s if k != 'm28' else np.nan
                continue
            # ridge: y - s = a + c*s, penalise a,c toward 0 (i.e. b=1+c)
            X = np.c_[np.ones(len(h)), h.s.to_numpy()]; r = (h.y - h.s).to_numpy()
            A = X.T @ X + lam * np.diag([0.0001, 1.0]) * len(h) / 1000; beta = np.linalg.solve(A, X.T @ r)
            out['cal'].loc[g.index] = g.s + beta[0] + beta[1] * g.s
            m = h[h.day > D - pd.Timedelta(days=30)].y.mean()
            out['m28'].loc[g.index] = m
            out['shr50'].loc[g.index] = 0.5 * g.s + 0.5 * m
            out['shr0'].loc[g.index] = m
    return pd.DataFrame(out)
def stats(df, A, lab):
    rows = []
    for sg in ('night', 'wkend', 'other'):
        g = df[df.seg == sg]; a = A.loc[g.index]
        for k in ('s', 'cal', 'shr50', 'shr0'):
            x = g.s if k == 's' else a[k]; ok = x.notna()
            dd = pd.DataFrame({'x': x[ok], 'y': g.y[ok], 'd': g.day[ok]}).groupby('d').mean()
            rows.append(dict(set=lab, seg=sg, arm=k, n=int(ok.sum()), corr_h=round(np.corrcoef(x[ok], g.y[ok])[0, 1], 3),
                             hit_h=round((np.sign(x[ok]) == np.sign(g.y[ok])).mean(), 3), corr_d=round(dd.x.corr(dd.y), 3),
                             hit_d=round((np.sign(dd.x) == np.sign(dd.y)).mean(), 3)))
    return pd.DataFrame(rows)
if __name__ == '__main__':
    rec = pd.concat([pd.read_parquet(f) for f in sorted(ROOT.glob('runs/research/sizing/rec_*.parquet'))]).drop_duplicates('delivery_utc')
    px = bk.load_prices(bk.newest_archive(bk.DEFAULT_HISTORY)).set_index('delivery_utc')
    H = build(rec.set_index('delivery_utc').s_hat, px.spread.reindex(rec.delivery_utc).to_numpy() if False else px.spread)
    AH = walk(H)
    lg = pd.DataFrame([json.loads(l) for l in open('/tmp/sfm/v2rb_shat.jsonl')]); lg['t'] = pd.to_datetime(lg.delivery_utc, utc=True)
    S = lg.drop_duplicates('t', keep='last').set_index('t').s_hat
    sp = {}
    for f in glob.glob('/tmp/sfrefit/rd_*.json') + glob.glob('/tmp/sfm/r_*.json'):
        J = json.load(open(f)); rows = J['market'] if 'market' in J else [r for d in J['days'] for r in d['rows']]
        for r in rows:
            if r.get('realised_available'): sp[pd.Timestamp(r.get('delivery_start') or r['delivery_utc']).tz_convert('UTC')] = r['spread_eur_mwh']
    sp = pd.Series(sp).sort_index(); sp = sp[~sp.index.duplicated(keep='last')]
    Lv = build(S, sp); AL = walk(Lv, prior=H)
    (HERE / 'out').mkdir(exist_ok=True)
    pd.concat([H, AH], axis=1).to_parquet(HERE / 'out/hist_adj.parquet'); pd.concat([Lv, AL], axis=1).to_parquet(HERE / 'out/live_adj.parquet')
    st = pd.concat([stats(H, AH, 'hist'), stats(Lv, AL, 'live')]); print(st.to_string(index=False))
    print('live span', Lv.index.min(), Lv.index.max(), 'days', Lv.day.nunique())
