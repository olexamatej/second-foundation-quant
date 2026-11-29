"""H3: day-level residual model. Ridge on standardized day features, target res = mean spread - mean Ŝ.
History: blocked monthly OOF (train on all other months). Live: fit on all history, predict 2025.
Shift per day = beta * pred, beta = OOF slope of res on pred (shrink by own skill). Writes shift_{arm}.json (day -> €).
  .venv/bin/python -I research/sf60_h3/model.py
"""
import json, numpy as np, pandas as pd
ph = pd.read_parquet('research/sf60_h3/panel_hist.parquet').dropna(subset=['res'])
pl = pd.read_parquet('research/sf60_h3/panel_live.parquet').dropna(subset=['res'])
LIVE = ['wind', 'solar', 'load', 'therm', 'net', 'wdisp', 'd_wind', 'd_solar', 'd_load', 'd_therm', 'd_net', 'sat', 'sun', 'mon']
ALL = LIVE + ['p_gas', 'dp_gas', 'p_co2', 'dp_co2', 'dp_coal', 'notice', 'd_notice']
ARMS = {'ridge_live': LIVE, 'ridge_all': ALL, 'dwind': ['d_wind'], 'dwind_dnet': ['d_wind', 'd_net']}


def fit(X, y, lam):
    mu, sd = X.mean(0), X.std(0) + 1e-9; Z = (X - mu) / sd
    b = np.linalg.solve(Z.T @ Z + lam * len(y) * np.eye(Z.shape[1]), Z.T @ (y - y.mean()))
    return lambda Xn: y.mean() * 0 + ((Xn - mu) / sd) @ b   # no intercept: level bias is not the angle


def stats(lab, d, pred):
    hit_old = (np.sign(d.s_hat) == np.sign(d.spread)).mean(); new = d.s_hat + pred
    hit_new = (np.sign(new) == np.sign(d.spread)).mean()
    big = d.spread.abs() > d.spread.abs().quantile(0.5)   # "whole day moves one way" days
    return (f'{lab:22s} n{len(d):4d} corr(pred,res) {np.corrcoef(pred, d.res)[0, 1]:+.3f} daily sign-hit {hit_old:.3f}->{hit_new:.3f}'
            f' | big-|S| days {(np.sign(d.s_hat) == np.sign(d.spread))[big].mean():.3f}->{(np.sign(new) == np.sign(d.spread))[big].mean():.3f}')


out = {}
for arm, cols in ARMS.items():
    for lam in (0.1, 1.0):
        Xh = ph[cols].fillna(0).to_numpy(); y = ph.res.to_numpy(); m = ph.index.to_period('M')
        oof = np.zeros(len(y))
        for mm in m.unique():
            tr = m != mm; oof[~tr] = fit(Xh[tr], y[tr], lam)(Xh[~tr])
        beta = float(np.clip(np.polyfit(oof, y, 1)[0], 0, 1))
        f = fit(Xh, y, lam)
        cl = [c for c in cols if c in pl.columns]
        if len(cl) == len(cols):
            pv = f(pl[cols].fillna(0).to_numpy())
        else:
            pv = None
        key = f'{arm}_l{lam}'
        print(key, 'beta', round(beta, 2))
        print('  ' + stats('hist OOF', ph, beta * oof))
        if pv is not None:
            print('  ' + stats('live all', pl, beta * pv))
            j = pl.index >= pd.Timestamp('2025-07-01', tz='UTC')
            print('  ' + stats('live Jul-Oct', pl[j], beta * pv[j]))
        out[key] = {'hist': {d.strftime('%Y-%m-%d'): float(v) for d, v in zip(ph.index, beta * oof)},
                    'live': {d.strftime('%Y-%m-%d'): float(v) for d, v in zip(pl.index, beta * pv)} if pv is not None else {},
                    'beta': beta}
json.dump(out, open('research/sf60_h3/shifts.json', 'w'))
