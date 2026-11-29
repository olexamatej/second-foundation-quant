"""Gate-legal candidates suggested by the reverse-engineered leader profiles.
C1 solar_sell   : q_h = -c * solar_shape_h (GW)                              (static sign, what r3 leaders do)
C2 solar_adapt  : q_h =  c * solar_shape_h * sign(trailing L-day solar-shape PnL ending D-2)
C3 hour_adapt   : q_h =  c * sign(trailing L-day mean of (spread_h - daymean) ending D-2)   (hour-of-day relative momentum)
PnL proxy: sum_h dq*s - K*((q0+dq)^2 - q0^2) with own impact K=0.0195 EUR/MWh per MW; q0 = our logged fills on r3, 0 elsewhere.
Reported per day, by period/month, t, ex-top-5 (drop 5 best days)."""
import sys, os, json, numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
from allhours import get
from features import hourly
K = 0.0195
A = get().copy()
A['solar_shape'] = (A.solar_fc - A.groupby('day').solar_fc.transform('mean')) / 1000
A['dev'] = A.spread - A.groupby('day').spread.transform('mean')
days = sorted(A.day.unique()); di = {d: i for i, d in enumerate(days)}
S = A.pivot(index='day', columns='h', values='spread').reindex(days)
SS = A.pivot(index='day', columns='h', values='solar_shape').reindex(days).fillna(0)
DV = A.pivot(index='day', columns='h', values='dev').reindex(days)
q0 = hourly().pivot(index='day', columns='h', values='our_q')
Q0 = q0.reindex(days).fillna(0)
# NOTE: calendar gaps (2026-10-18..2026-11-22 has no forecasts) -> trailing windows use rows, i.e. previous available days, lag 2 rows.
def per(d):
    if d < '2024-01-01': return '2023'
    if d < '2025-01-01': return '2024'
    if d < '2025-07-31': return 'r1'
    if d < '2026-11-23': return 'r2'
    return 'r3'
def pnl(dq):
    s = S.values; q = Q0.values
    v = np.nansum(dq * s, 1) - K * np.nansum((q + dq) ** 2 - q ** 2, 1)
    return pd.Series(v, index=days)
def report(name, x):
    rows = []
    for p in ('2023', '2024', 'r1', 'r2', 'r3'):
        v = x[[per(d) == p for d in x.index]].dropna()
        rows.append(f'{p}:{v.mean():7.0f}({v.mean()/v.std()*np.sqrt(len(v)):5.1f})')
    r3 = x[x.index >= '2026-11-23'].dropna()
    hist = x[x.index < '2025-01-01'].dropna()
    ex5 = r3.sort_values().iloc[:-5].mean()
    mon = ' '.join(f'{m}:{v:.0f}' for m, v in r3.groupby(r3.index.str[:7]).mean().items())
    print(f'{name:28s} ' + ' '.join(rows) + f' | r3 ex-top5 {ex5:.0f} | {mon}')
    return dict(name=name, t_hist=hist.mean()/hist.std()*np.sqrt(len(hist)), r3=r3.mean(), t_r3=r3.mean()/r3.std()*np.sqrt(len(r3)), ex5=ex5)
if __name__ == '__main__':
    out = []
    for c in (5, 10, 20):
        out.append(report(f'C1 solar_sell c={c}MW/GW', pnl(np.clip(-c * SS.values, -180, 180))))
    Xs = pd.Series(np.nansum(SS.values * S.values, 1), index=days)  # solar-shape PnL per MW/GW
    for L in (14, 28, 56):
        sg = np.sign(Xs.shift(2).rolling(L, min_periods=5).mean()).fillna(0).values[:, None]
        for c in (10,):
            out.append(report(f'C2 solar_adapt L={L} c={c}', pnl(np.clip(c * SS.values * sg, -180, 180))))
    for L in (14, 28, 56):
        sg = np.sign(DV.shift(2).rolling(L, min_periods=5).mean()).fillna(0).values
        for c in (10, 30):
            out.append(report(f'C3 hour_adapt L={L} c={c}', pnl(c * sg)))
    # C4 = the live shape tilt (72b19ae: +2 MW per EUR of 14-day hour shape) at larger sizes, i.e. leader-sized
    sh14 = DV.shift(2).rolling(14, min_periods=5).mean().fillna(0).values
    for c in (2, 4, 6):
        out.append(report(f'C4 shape14 lin c={c}MW/EUR', pnl(np.clip(c * sh14, -180, 180))))
    # C5 = C4 c=2 (live) plus solar_adapt L=28 c=10 on top
    sg = np.sign(Xs.shift(2).rolling(28, min_periods=5).mean()).fillna(0).values[:, None]
    base = np.clip(2 * sh14, -180, 180)
    x_base = pnl(base); x_both = pnl(np.clip(base + 10 * SS.values * sg, -180, 180))
    out.append(report('C5 shape14x2 + solar_adapt', x_both - x_base))
    pd.DataFrame(out).to_csv(os.path.join(os.path.dirname(__file__), 'out_cand.csv'), index=False)
