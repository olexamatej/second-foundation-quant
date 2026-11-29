"""Q2: gate-legal adaptive night/hour tilts as increments over the live book. Grid PRE-REGISTERED below (written before
any candidate was scored; no knob was changed after seeing results).
Proxy (hard-rule impact form): pnl(q) = q*(y - K*q), y = s + K*q0 (spread without our own impact), q0 = our actual
hourly net (krejzac; 0 in 2023-24). Increment dPnL_d = sum_h [dq*y - K*((q0+dq)^2 - q0^2)]. K 0.0195 (and 0.03).
Signals use only spreads/components of days <= D-2 (shift(2) on a full calendar index).
Residual signals need D-2 realised wind/solar/load/thermal at the gate (ex-post components) - feed check needed.
Periods: hist 2023-24 (no crowd), r1, r2 (60 MW), r3 (180 MW, 2026-11-23..2027-06-28). OOS = 2027-05-01..06-28
(after the April observation that motivated this thread)."""
import os
import numpy as np, pandas as pd

R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')
X = pd.read_parquet(os.path.join(R, 'data', 'opp180_night', 'hourly.parquet'))
X = X[X.groupby('day').h.transform('count') == 24].copy()
X['rel'] = X.spread - X.groupby('day').spread.transform('mean')
X['res'] = X.c_residual - X.groupby('day').c_residual.transform('mean')
# full calendar index so shift(2) = D-2; the one partial day (2024-12-31, 12 h) stays NaN and is skipped
days = list(pd.date_range(X.day.min(), X.day.max()).strftime('%Y-%m-%d'))
P = lambda c: X.pivot(index='day', columns='h', values=c).reindex(days)
S, REL, RES, RESL, Q0 = P('spread'), P('rel'), P('res'), P('c_residual'), P('our_net').fillna(0)
H = np.arange(24)
NIGHT = H < 6
ALL = np.ones(24, bool)
DAYH = ~NIGHT


def trail(M, L):
    return M.shift(2).rolling(L, min_periods=max(5, L // 2)).mean().fillna(0)


def per(d):
    return 'hist' if d < '2025-01-01' else 'r1' if d < '2025-07-31' else 'r2' if d < '2026-11-23' else 'r3'


PER = pd.Series([per(d) for d in days], index=days)


def pnl(dq, K):
    y = S + K * Q0
    v = (dq * y).sum(axis=1) - K * ((Q0 + dq) ** 2 - Q0 ** 2).sum(axis=1)
    return v.where((dq.abs().sum(axis=1) > 0) & S.notna().all(axis=1))


def mask(M, hours):
    return M.where(np.repeat(hours[None, :], len(days), 0), 0.0)


def gated(dq, L=28):
    """Own-PnL gate: trade dq on day D only if its own proxy PnL over D-L-1..D-2 is > 0 (gate-legal)."""
    g = pnl(dq, 0.0195).fillna(0).shift(2).rolling(L, min_periods=10).sum() > 0
    return dq.mul(g.astype(float), axis=0)


# ---------------- PRE-REGISTERED GRID ----------------
GRID = {}
for L in (14, 28):
    for c in (1, 2):
        GRID[f'N_rel{L}x{c}'] = (mask(c * trail(REL, L), NIGHT), f'night 00-05: +{c} MW/EUR of {L}d spread hour shape')
        GRID[f'N_res{L}x{c}'] = (mask(c * trail(RES, L), NIGHT), f'night 00-05: +{c} MW/EUR of {L}d residual hour shape')
GRID['N_lvl14x1'] = (mask(trail(S, 14), NIGHT), 'night 00-05: +1 MW/EUR of 14d mean spread level per hour')
GRID['N_reslvl14x1'] = (mask(trail(RESL, 14), NIGHT), 'night 00-05: +1 MW/EUR of 14d mean residual level per hour')
GRID['N_res14x2_gate'] = (gated(GRID['N_res14x2'][0]), 'N_res14x2 traded only if own trailing-28d proxy PnL > 0')
GRID['N_rel14x2_gate'] = (gated(GRID['N_rel14x2'][0]), 'N_rel14x2 traded only if own trailing-28d proxy PnL > 0')
GRID['D_res14x2'] = (mask(2 * trail(RES, 14), DAYH), 'day 06-23: +2 MW/EUR residual shape (= mid180 E1, fresh data)')
GRID['D_res14x2_gate'] = (gated(GRID['D_res14x2'][0]), 'D_res14x2 with own-PnL gate')
GRID['A_res14x2'] = (mask(2 * trail(RES, 14), ALL), 'all 24 h: +2 MW/EUR residual shape')
GRID['A_res14x2_gate'] = (gated(GRID['A_res14x2'][0]), 'A_res14x2 with own-PnL gate')
# reference only (NOT eligible: hours picked on April r3 data) - checks the April pattern out of sample
st = np.zeros(24); st[1:6] = -20; st[[14, 15, 17, 18, 19]] = +20
GRID['REF_static_apr'] = (pd.DataFrame(np.repeat(st[None, :], len(days), 0), index=days, columns=range(24)),
                          'REFERENCE: static -20 MW 01-05, +20 MW 14-15/17-19 (April-picked, not eligible)')
# ------------------------------------------------------


def t(v):
    v = v.dropna(); return v.mean() / v.std() * np.sqrt(len(v)) if len(v) > 2 and v.std() > 0 else np.nan


def f(v):
    v = v.dropna(); return f'{v.mean():+6.0f}({t(v):+4.1f})' if len(v) else '   n/a'


rows = []
for name, (dq, rule) in GRID.items():
    for K in (0.0195, 0.03):
        x = pnl(dq, K)
        r3, hist = x[PER == 'r3'].dropna(), x[PER == 'hist'].dropna()
        oos = r3[r3.index >= '2027-05-01']
        ex5 = r3.sort_values().iloc[:-5].mean()
        th, tl = t(hist), t(r3)
        z = (th + tl) / np.sqrt(2)
        A = bool(th >= 2 and r3.mean() >= 0 and ex5 > 0)
        B = bool(np.sign(th) == np.sign(tl) and z >= 2)
        mon = r3.groupby(r3.index.str[:7]).mean()
        verdict = 'PASS_A' if A else 'PASS_B' if B else ('PROMISING' if tl >= 2 else 'KILL')
        if name.startswith('REF'): verdict = 'REFERENCE'
        print(f'{name:16s} K={K}: hist {f(hist)} r1 {f(x[PER == "r1"])} r2 {f(x[PER == "r2"])} r3 {f(r3)} '
              f'OOS May-Jun {f(oos)} ex5 {ex5:+.0f} z {z:+.2f} -> {verdict}')
        if K == 0.0195:
            print('    r3 months ' + ' '.join(f'{k[2:]}:{v:+.0f}' for k, v in mon.items())
                  + f' | months+ {int((mon > 0).sum())}/{len(mon)} | mean |dq| r3 {dq[PER == "r3"].abs().values.mean():.1f} MW')
        rows.append(dict(name=name, K=K, rule=rule, hist_t=round(th, 2), r1_t=round(t(x[PER == 'r1']), 2),
                         r2_t=round(t(x[PER == 'r2']), 2), r3_eur_d=round(r3.mean()), r3_t=round(tl, 2),
                         oos_eur_d=round(oos.mean()), oos_t=round(t(oos), 2), ex_top5=round(ex5), z=round(z, 2),
                         months_pos=f'{int((mon > 0).sum())}/{len(mon)}', verdict=verdict))
pd.DataFrame(rows).to_csv(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'out_cand.csv'), index=False)
print(f'\ndata: {days[0]}..{days[-1]}  r3 days {int((PER == "r3").sum())}  OOS days {int((PER.index >= "2027-05-01").sum())}')
