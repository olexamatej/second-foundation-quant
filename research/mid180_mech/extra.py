"""Robustness of the residual-shape predictor (res-N) as an increment over the live book (same proxy as pred.py):
window 7/14/28, where it earns (hour blocks), adaptive on/off gate (only when its own trailing PnL ending D-2 > 0),
freshest days without our S_hat (2027-04-05..04-13: standalone tilt PnL, no base book), and the same adaptive gate
on the no-crowd history (hist.py panel)."""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
import pred as M

days = np.array(M.days); r3 = np.array([d >= '2026-11-23' for d in days]); r2 = ~r3; ok = M.ok_day
H = M.H
R = M.Cdv['residual']


def tt(x): return x.mean() / x.std() * np.sqrt(len(x))


def gate(X, L):
    """1 when the tilt's own past PnL proxy (sum_h X*y_dv over rows ending D-2, mean of L) > 0."""
    g = pd.Series(np.nansum(X * M.DV.values, 1), index=days).shift(2).rolling(L, min_periods=10).mean()
    return (g > 0).astype(float).values[:, None]


def line(name, X, c=2, K=0.0195):
    inc = M.pnl(M.book(M.base_tilt + c * X), K) - M.pnl(M.q_live, K)
    x2, x3 = inc[r2 & ok], inc[r3 & ok]
    s3 = pd.Series(x3, index=days[r3 & ok]); mon = s3.groupby(s3.index.str[:7]).mean()
    half = s3.index[len(s3) // 2]
    print(f'{name:30s} K{K:.4f} r2 {x2.mean():+6.0f}({tt(x2):+4.1f}) r3 {x3.mean():+6.0f}({tt(x3):+4.1f}) ex5 {np.sort(x3)[:-5].mean():+6.0f} '
          f'H1 {s3[s3.index < half].mean():+6.0f} H2 {s3[s3.index >= half].mean():+6.0f} z {(tt(x2) + tt(x3)) / np.sqrt(2):+.2f} | '
          + ' '.join(f'{m[5:]}:{v:+.0f}' for m, v in mon.items()))
    return inc


pd.set_option('display.width', 250)
print('--- window ---')
for n in (7, 14, 21, 28):
    line(f'res{n} c=2', M.trail(R, n).fillna(0).values)
res14 = M.trail(R, 14).fillna(0).values
print('--- where res14 c=2 earns: increment restricted to hour blocks ---')
for nm, lo, hi in (('06-08', 6, 8), ('09-14', 9, 14), ('15-18', 15, 18), ('19-23', 19, 23)):
    line(f'res14 c=2 only {nm}', np.where((H >= lo) & (H <= hi), res14, 0))
print('--- adaptive gate (on when own trailing PnL > 0) ---')
for L in (28, 56):
    for K in (0.0195, 0.03):
        line(f'res14 c=2 gated L={L}', res14 * gate(res14, L), K=K)
        line(f'res14 c=4 gated L={L}', res14 * gate(res14, L), c=4, K=K)
print('--- K 0.03, c 1..4 ungated ---')
for c in (1, 2, 3, 4):
    line(f'res14 c={c}', res14, c=c, K=0.03)
print('--- res14 on top, plus shape14 halved (2 -> 1) ---')
inc = M.pnl(M.book(M.base_tilt - 1 * M.sh14 + 2 * res14), 0.0195) - M.pnl(M.q_live, 0.0195)
print('sh14x1 + res14x2 vs live: r2', round(inc[r2 & ok].mean()), round(tt(inc[r2 & ok]), 1), ' r3', round(inc[r3 & ok].mean()), round(tt(inc[r3 & ok]), 1))

print('--- freshest days without S_hat (standalone tilt, no base): c=2*res14, hours 06-23 ---')
fresh = days > '2027-04-04'
q = np.where(H >= 6, np.clip(2 * res14, -180, 180), 0)
st = np.nansum(q * M.Y.values - 0.0195 * q * q, 1)
print(pd.Series(st[fresh], index=days[fresh]).round(0).to_dict(), ' mean', round(st[fresh].mean()))
s3 = st[r3]; print('standalone over all r3 days', round(s3.mean()), 't', round(tt(s3), 1), ' r2', round(st[r2].mean()), round(tt(st[r2]), 1))

print('--- adaptive gate on the no-crowd history (hist.py panel; base 2*sh14 only) ---')
import hist as Hh
g = pd.Series(np.nansum(Hh.res14 * Hh.YD.values, 1)).shift(2).rolling(56, min_periods=10).mean()
gg = (g > 0).astype(float).values[:, None]
for c in (2, 4):
    Hh.rep(f'+res14 c={c} gated56', Hh.pnl(2 * Hh.sh14 + c * Hh.res14 * gg) - Hh.base)
print('share of days gated on by period:', pd.Series(gg[:, 0]).groupby(Hh.period).mean().round(2).to_dict())
