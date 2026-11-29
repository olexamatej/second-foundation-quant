"""sf_r8_li diagnostics (not pre-registered, informational): proxy sanity at lag 0, multi-day means,
leader residual stance (stance minus market sign), one-sided days. Usage: a.py's argv + optional 'dev'."""
import sys
import numpy as np, pandas as pd
sys.argv += []
import importlib.util
spec = importlib.util.spec_from_file_location('a', __file__.replace('b.py', 'a.py'))
a = importlib.util.module_from_spec(spec); spec.loader.exec_module(a)

S, P, fs, y, dsgn, idx, DEV = a.S, a.P, a.fs, a.y, a.dsgn, a.idx, a.DEV
cut = pd.Timestamp('2026-01-01')


def top5_at(D):
    hist = P.loc[:D - pd.Timedelta(days=2)].iloc[-60:]
    return hist.sum().sort_values(ascending=False).index[:5] if len(hist) >= 20 else None


rec = {}
for D in idx:
    t5 = top5_at(D)
    if t5 is None:
        continue
    r = {'lag0': S.loc[D, t5].mean()}
    for L in (2, 3):
        X = D - pd.Timedelta(days=L)
        if X in S.index:
            r[f'l{L}'] = S.loc[X, t5].mean()
            r[f'res{L}'] = r[f'l{L}'] - S.loc[X].mean()          # leaders vs field on same day
    win = [D - pd.Timedelta(days=k) for k in range(3, 8) if D - pd.Timedelta(days=k) in S.index]
    if len(win) >= 3:
        r['m3_7'] = S.loc[win, t5].mean(axis=1).mean()
        r['mkt3_7'] = dsgn.loc[win].mean()
        r['res3_7'] = r['m3_7'] - S.loc[win].mean(axis=1).mean()
    rec[D] = r
G = pd.DataFrame(rec).T
one = pd.Series({pd.Timestamp(r['day']): r['regime'].startswith('one') for r in a.rows})
for lab, ix in [('dev', G.index[G.index < cut])] + ([] if DEV else [('held-out', G.index[G.index >= cut])]):
    print(f"--- {lab} n={len(ix)}")
    for c in G.columns:
        sig = G.loc[ix, c].astype(float)
        if c.startswith('res'):
            sig = sig / sig.std()
        sig = sig.clip(-1, 1)
        pnl = sig * y.reindex(ix)
        cr = np.corrcoef(sig.fillna(0), dsgn.reindex(ix))[0, 1]
        o = one.reindex(ix).fillna(False).values
        print(f"{c:6s} corr {cr:+.3f} | {a.stat(pnl)} | one-sided only {a.stat(pnl[o])}")
