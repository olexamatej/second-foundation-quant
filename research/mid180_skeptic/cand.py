"""Midday-short candidates as an INCREMENT over the current live book Q0 (b0.025 + nonight + nobuy10-13 + shape14x2 +
jump20, rebuilt per day from gate data; Ŝ part only where we have the gate Ŝ, 2025-01.., else 0).
Own impact K=0.0195 (also 0.03). All signals gate-legal (trailing windows end D-2; solar = gate provider mean).
Tier A: t_hist>=2 (2023+2024+r1+r2 pooled = pre-r3), r3 not worse, r3 ex-top-5>0.  Tier B: same sign, z>=2.
Also: value of the live BUY_OFF 10-13 (book with it minus book without it), and of the shape tilt."""
import sys, os, numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import S, DV, PER, days, trail, tstat, inc, live_book, Q0, SOL, HRS, CAP
MID = ((HRS >= 9) & (HRS <= 14)).astype(float)
SS = ((SOL - SOL.mean(axis=1).values[:, None]) / 1000).fillna(0).values
M = DV.iloc[:, 9:15].mean(axis=1)
def sgn_trail(L): return np.sign(trail(M.to_frame(), L)[0]).fillna(0).values[:, None]
XS = pd.Series(np.nansum(SS * S.values, 1), index=days)
C = {
    'S10 static -10MW 09-14': lambda: -10 * MID,
    'S20 static -20MW 09-14': lambda: -20 * MID,
    'S40 static -40MW 09-14': lambda: -40 * MID,
    'SOL10 static -10MW/GW solar shape': lambda: -10 * SS,
    'AD20 -20MW 09-14 x sign(trail28 mid, D-2)': lambda: 20 * MID * sgn_trail(28),
    'AD20 L56': lambda: 20 * MID * sgn_trail(56),
    'SOLAD10 (C2) +-10MW/GW, sign trail28 solar PnL': lambda: 10 * SS * np.sign(XS.shift(2).rolling(28, min_periods=5).mean()).fillna(0).values[:, None],
    'SHx4 shape14 2->4 MW/EUR (all h)': lambda: 2 * trail(DV, 14).fillna(0).values,
    'SHMID shape14 +2 MW/EUR at 09-14 only': lambda: 2 * trail(DV, 14).fillna(0).values * MID,
}
def summarize(name, x):
    pre = x[PER != 'r3'].dropna(); r3 = x[PER == 'r3'].dropna()
    th, tr = tstat(pre), tstat(r3); ex5 = r3.sort_values().iloc[:-5].mean()
    mo = r3.groupby(r3.index.str[:7]).mean(); h = len(r3) // 2
    per = {p: (x[PER == p].mean(), tstat(x[PER == p])) for p in ('2023', '2024', 'r1', 'r2')}
    z = (th + tr) / np.sqrt(2)
    tierA = th >= 2 and r3.mean() >= 0 and ex5 > 0
    tierB = np.sign(th) == np.sign(tr) and z >= 2
    v = 'PASS_A' if tierA else 'PASS_B' if tierB else ('PROMISING' if tr >= 2 and ex5 > 0 and not (th <= -2) else 'KILL')
    return dict(name=name, hist_mean=pre.mean(), hist_t=th, **{f'{p}': f'{a:+.0f}({b:+.1f})' for p, (a, b) in per.items()},
                r3=r3.mean(), r3_t=tr, ex5=ex5, h1=r3.iloc[:h].mean(), h2=r3.iloc[h:].mean(), months_pos=f'{(mo > 0).sum()}/{len(mo)}',
                months=' '.join(f'{k[2:]}:{v/1e3:+.1f}' for k, v in mo.items()), z=z, verdict=v)
rows = []
for K in (0.0195, 0.03):
    for name, f in C.items():
        rows.append(dict(K=K, **summarize(name, inc(f(), K=K))))
    # value of live pieces (book with piece minus book without)
    q_nob = live_book(buy_off=False)
    rows.append(dict(K=K, **summarize('LIVE BUY_OFF 10-13 value', inc(Q0 - q_nob, K=K, q0=q_nob))))
    q_nosh = live_book(shape_mult=0.0)
    rows.append(dict(K=K, **summarize('LIVE shape14x2 value', inc(Q0 - q_nosh, K=K, q0=q_nosh))))
R = pd.DataFrame(rows)
pd.set_option('display.width', 250); pd.set_option('display.max_columns', 30); pd.set_option('display.max_colwidth', 60)
for K in (0.0195, 0.03):
    print(f'\n=== K={K}  (EUR/day; pre-r3 = 2023..r2 pooled) ===')
    r = R[R.K == K]
    print(r[['name', 'hist_mean', 'hist_t', '2023', '2024', 'r1', 'r2', 'r3', 'r3_t', 'ex5', 'h1', 'h2', 'z', 'verdict']].round(2).to_string(index=False))
    print(r[['name', 'months_pos', 'months']].to_string(index=False))
R.to_csv(os.path.join(os.path.dirname(__file__), 'out_cand.csv'), index=False)
