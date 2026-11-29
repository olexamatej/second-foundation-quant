"""Full sizing grid as increments over the live book (lib.py).  Writes out_grid.csv and out_grid.txt.
Config axes: c (MW per EUR of shape) {2,3,4,6,8}; N (lookback days) {7,14,21,28}; hours all | 08-15 (live 2x14 elsewhere);
side sym | sell (only the selling part of the change vs live is added); BUY_OFF 10-13 on | off.
Plus solar-adaptive (lead180_reverse C2) +-cs MW/GW of solar shape, sign of trailing L-day solar-shape PnL to D-2,
added on top of the live shape tilt, or replacing it."""
import os, sys, itertools, numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import *

HERE = os.path.dirname(os.path.abspath(__file__))
MID = (HOUR >= 8) & (HOUR <= 15)
LIVE_SH = 2.0 * SH[14]


def shape_tilt(c, N, hours, side):
    new = c * SH[N]
    if hours == 'mid': new = np.where(MID, new, LIVE_SH)
    extra = new - LIVE_SH
    if side == 'sell': extra = np.minimum(extra, 0.0)
    return LIVE_SH + extra


def configs():
    for c, N, hours, side, bo in itertools.product((2, 3, 4, 6, 8), (7, 14, 21, 28), ('all', 'mid'), ('sym', 'sell'), (1, 0)):
        if c == 2 and N == 14 and (hours == 'mid' or side == 'sell') : continue  # identical to live
        name = f'shape c{c} N{N} {hours} {side} bo{bo}'
        yield name, dict(kind='shape', c=c, N=N, hours=hours, side=side, bo=bo), shape_tilt(c, N, hours, side) + TILT_JUMP, bo
    for cs, L, mode, bo in itertools.product((5, 10, 20), (14, 28, 56), ('add', 'repl'), (1, 0)):
        base = LIVE_SH if mode == 'add' else 0.0
        name = f'solar cs{cs} L{L} {mode} bo{bo}'
        yield name, dict(kind='solar', c=cs, N=L, hours=mode, side='sym', bo=bo), base + cs * SS * solar_sign(L) + TILT_JUMP, bo


def run():
    rows, incs = [], {}
    for name, meta, tilt, bo in configs():
        q = book(tilt, buyoff=bool(bo))
        for K in (0.0195, 0.03):
            x = inc(q, K)
            s = summary(x); s.update(meta); s.update(name=name, K=K, mid_mw=np.mean(np.where(MID, q, 0)[PER == 'r3'][:, 9:15]))
            rows.append(s)
            if K == 0.0195: incs[name] = x
    G = pd.DataFrame(rows)
    G.to_csv(os.path.join(HERE, 'out_grid.csv'), index=False)
    pd.DataFrame(incs).to_parquet(os.path.join(DATA_DIR, 'incs.parquet'))
    return G


DATA_DIR = os.path.join(HERE, '..', '..', 'data', 'mid180_size')

if __name__ == '__main__':
    G = run()
    pd.set_option('display.width', 250); pd.set_option('display.max_rows', 500)
    cols = ['name', 'r3', 't_r3', 'ex5', 'worst', 'h1', 'h2', 'mpos', 'mon', 'r2', 't_r2', 't_hist', 't_2324', 'z', 'mid_mw']
    with open(os.path.join(HERE, 'out_grid.txt'), 'w') as f:
        for K in (0.0195, 0.03):
            g = G[G.K == K].sort_values('t_r3', ascending=False)
            f.write(f'\n=== K={K}  increments vs live (b0.025+nonight+nobuy10-13+shape14x2+jump20), EUR/day; sorted by t_r3 ===\n')
            f.write(g[cols].round(2).to_string(index=False) + '\n')
    print(open(os.path.join(HERE, 'out_grid.txt')).read()[:12000])
