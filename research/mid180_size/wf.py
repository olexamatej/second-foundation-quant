"""Walk-forward size choice (trailing data only) + decomposition of the leading candidates.
WF: on each day D pick the config with the best trailing W-day summed increment over the days D-W-1..D-2
(realised spreads of D-1 are not known at the gate); live (increment 0) is always one of the choices.
Writes out_wf.txt."""
import os, sys, numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import *
from grid import shape_tilt, DATA_DIR, MID, LIVE_SH

HERE = os.path.dirname(os.path.abspath(__file__))
I = pd.read_parquet(os.path.join(DATA_DIR, 'incs.parquet'))
I['live'] = 0.0
I.loc[~full, :] = np.nan
lines = []


def out(s=''):
    print(s); lines.append(s)


COLS = ['r3', 't_r3', 'ex5', 'worst', 'h1', 't_h1', 'h2', 't_h2', 'mpos', 'mon', 'r2', 't_r2', 't_hist', 't_2324', 'z']


def row(name, x):
    s = summary(x)
    out(f'{name:44s} r3 {s["r3"]:+6.0f} (t {s["t_r3"]:+.2f}) ex5 {s["ex5"]:+6.0f} worst {s["worst"]/1e3:+6.1f}k '
        f'h1 {s["h1"]:+6.0f}({s["t_h1"]:+.1f}) h2 {s["h2"]:+6.0f}({s["t_h2"]:+.1f}) m+ {s["mpos"]} | {s["mon"]} | '
        f'r2 {s["r2"]:+6.0f}({s["t_r2"]:+.1f}) pre-r3 t {s["t_hist"]:+.2f} 23-24 t {s["t_2324"]:+.2f} z {s["z"]:+.2f}')
    return s


def wf(cols, W):
    cols = ['live'] + [c for c in cols if c != 'live']  # ties (e.g. no history yet) go to live
    X = I[cols]
    tr = X.fillna(0).rolling(W, min_periods=W // 2).sum().shift(2).fillna(0)  # rows are calendar days, ending D-2
    pick = tr.idxmax(axis=1)
    v = np.array([X.at[d, p] for d, p in zip(X.index, pick)])
    return pd.Series(v, index=X.index), pick


out('=== Walk-forward size choice, K=0.0195, increments vs live ===')
fam = {
    'c only (N14 all sym bo1)': [f'shape c{c} N14 all sym bo1' for c in (3, 4, 6, 8)] + ['live'],
    'shape grid (all 159)': [c for c in I.columns if c.startswith('shape')] + ['live'],
    'solar add cs (L56 bo1)': [f'solar cs{c} L56 add bo1' for c in (5, 10, 20)] + ['live'],
    'everything': list(I.columns),
}
for fname, cols in fam.items():
    for W in (28, 56, 84):
        x, pick = wf(cols, W)
        r3p = pick[pick.index >= '2026-11-23']
        row(f'WF {fname} W{W}', x)
        out(f'      r3 picks: ' + ', '.join(f'{k}:{v}' for k, v in r3p.value_counts().head(4).items()))

out('\n=== Decomposition (K=0.0195 / 0.03) ===')
SOL56 = 5 * SS * solar_sign(56); SOL28 = 5 * SS * solar_sign(28)
cands = {
    'A  remove BUY_OFF only': (LIVE_SH + TILT_JUMP, False),
    'B  solar cs5 L56 add (BUY_OFF kept)': (LIVE_SH + SOL56 + TILT_JUMP, True),
    'C  solar cs5 L56 add, BUY_OFF removed': (LIVE_SH + SOL56 + TILT_JUMP, False),
    'D  shape c3 N14 (BUY_OFF kept)': (shape_tilt(3, 14, 'all', 'sym') + TILT_JUMP, True),
    'E  shape c3 N14 + solar cs5 L56': (shape_tilt(3, 14, 'all', 'sym') + SOL56 + TILT_JUMP, True),
    'F  shape c3 N14 + solar cs5 L56, no BUY_OFF': (shape_tilt(3, 14, 'all', 'sym') + SOL56 + TILT_JUMP, False),
    'G  solar cs10 L56 add (BUY_OFF kept)': (LIVE_SH + 2 * SOL56 + TILT_JUMP, True),
}
Q = {k: book(t, buyoff=b) for k, (t, b) in cands.items()}
for K in (0.0195, 0.03):
    out(f'-- K={K}')
    for k, q in Q.items():
        row(k, inc(q, K))
    qa = Q['A  remove BUY_OFF only']
    row('C over A (solar add given no BUY_OFF)', inc(Q['C  solar cs5 L56 add, BUY_OFF removed'], K) - inc(qa, K))
    row('E over D (solar add given c3)', inc(Q['E  shape c3 N14 + solar cs5 L56'], K) - inc(Q['D  shape c3 N14 (BUY_OFF kept)'], K))

out('\n=== Crowd reaction: midday (09-14) spread raised by delta EUR/MWh (edge decays), K=0.0195, r3 ===')
for k in ('B  solar cs5 L56 add (BUY_OFF kept)', 'D  shape c3 N14 (BUY_OFF kept)', 'E  shape c3 N14 + solar cs5 L56', 'G  solar cs10 L56 add (BUY_OFF kept)'):
    s = []
    for dlt in (0, 2.5, 5, 10):
        x = inc(Q[k], 0.0195, dlt); x = x[x.index >= '2026-11-23'].dropna(); s.append(f'd{dlt}: {x.mean():+6.0f}')
    out(f'{k:44s} ' + '  '.join(s))

out('\n=== Worst r3 days, candidate B and E (K=0.0195) ===')
for k in ('B  solar cs5 L56 add (BUY_OFF kept)', 'E  shape c3 N14 + solar cs5 L56'):
    x = inc(Q[k], 0.0195); x = x[x.index >= '2026-11-23'].dropna().sort_values()
    out(f'{k}: worst ' + ', '.join(f'{d}:{v/1e3:+.1f}k' for d, v in x.head(4).items()) + ' | best ' + ', '.join(f'{d}:{v/1e3:+.1f}k' for d, v in x.tail(4).items()))
    i = [DI[d] for d in DAYS if d >= '2026-11-23' and full[DI[d]]]
    dq = Q[k][i] - Q_LIVE[i]
    out(f'   mean extra MW by hour (r3): ' + ' '.join(f'{h}:{v:+.0f}' for h, v in enumerate(dq.mean(0)) if abs(v) >= 0.5))
    out(f'   mean live MW 09-14 {Q_LIVE[i][:, 9:15].mean():+.1f}, new {Q[k][i][:, 9:15].mean():+.1f}')

open(os.path.join(HERE, 'out_wf.txt'), 'w').write('\n'.join(lines) + '\n')
