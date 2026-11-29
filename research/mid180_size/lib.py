"""Day x hour arrays and the book model for the sizing grid.

Live book (bot/strategy.py, 9b3d97f), per hour h of delivery day D:
  q = clip(0.025*S_hat/0.039 + 2*shape14_h + 20*z_jump*w(h), +-cap);  q = 0 for h in 00-05;  q = 0 if q > 0 and h in 10-13.
shape_N_h = mean over calendar days D-N-1..D-2 of (spread_h - that day's mean spread), needs >= max(5, N//2) days.
z_jump = (provider-mean wind fc D 00:00 - D-1 23:00 - 300)/2300; w = 1 (h<12), .5 (12-17), 0.
Variants change the tilt and the BUY_OFF rule; the S_hat part is shared.

PnL of a book Q with impact K (EUR/MWh per MW of our net):  sum_h Q*(y_clean - K*Q),  y_clean = y + K*n_act
(the observed spread already carries our actual fills n_act).  Increment vs live = PnL(Q_new) - PnL(Q_live)
= sum dq*y_live - K*dq*(Q_live + dq)... with y_live = y_clean - K*Q_live, i.e. the q*y - K*q*(n_live+q) form.
No crowd reaction to our increment is assumed (other teams' positions fixed); see README for the decay test."""
import os, sys, numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build import get

BETA, KREAL = 0.025, 0.0195
P = get()
DAYS = pd.date_range(P.day.min(), P.day.max(), freq='D').strftime('%Y-%m-%d').tolist()
DI = {d: i for i, d in enumerate(DAYS)}
ND = len(DAYS)


def _arr(col):
    a = np.full((ND, 24), np.nan)
    a[P.day.map(DI).values, P.h.values] = P[col].values.astype(float)
    return a


Y = _arr('y'); NACT = np.nan_to_num(_arr('n_act')); SOL = _arr('solar_fc'); WIND = _arr('wind_fc'); SLOG = _arr('s_logged')
STRAT = pd.Series(P.groupby('day').strategy.first()).reindex(DAYS).fillna('').values
full = (np.isfinite(Y).sum(1) == 24)
CAP = np.where(np.array(DAYS) >= '2026-11-23', 180.0, 60.0)[:, None]
HOUR = np.arange(24)[None, :]
PER = np.array(['hist' if d < '2025-01-01' else 'r1' if d < '2025-07-31' else 'r2' if d < '2026-11-23' else 'r3' for d in DAYS])

REL = Y - np.nanmean(Y, 1, keepdims=True)
REL[np.isfinite(Y).sum(1) < 20] = np.nan


def shape(N):
    """calendar window D-N-1..D-2 (as bot.hour_shape)."""
    out = np.zeros((ND, 24))
    ok = np.isfinite(REL).all(1)  # bot keeps days with >= 20 hours; full days here
    R = np.where(ok[:, None], REL, 0.0); c = ok.astype(float)
    cs = np.vstack([np.zeros((1, 24)), np.cumsum(R, 0)]); cc = np.concatenate([[0], np.cumsum(c)])
    for i in range(ND):
        a, b = max(0, i - N - 1), i - 1  # rows a..b-1 = D-N-1..D-2
        if b <= a: continue
        n = cc[b] - cc[a]
        if n >= max(5, N // 2): out[i] = (cs[b] - cs[a]) / n
    return out


def jump_z():
    z = np.zeros(ND)
    for i in range(1, ND):
        a, b = WIND[i, 0], WIND[i - 1, 23]
        if np.isfinite(a) and np.isfinite(b): z[i] = (a - b - 300.0) / 2300.0
    return z


JW = np.where(HOUR < 12, 1.0, np.where(HOUR < 18, 0.5, 0.0))
TILT_JUMP = 20.0 * jump_z()[:, None] * JW
SH = {N: shape(N) for N in (7, 14, 21, 28)}
TILT_LIVE = 2.0 * SH[14] + TILT_JUMP

# solar shape (GW) and C2 sign
SS = np.nan_to_num((SOL - np.nanmean(SOL, 1, keepdims=True)) / 1000.0)
XS = np.where(np.isfinite(SOL).all(1) & full, np.nansum(SS * np.nan_to_num(Y), 1), np.nan)


def solar_sign(L):
    s = pd.Series(XS).shift(2).rolling(L, min_periods=5).mean()
    return np.sign(s.fillna(0).values)[:, None]


# S_hat part. Tilted records: remove modelled live tilt (shape since shape14x2, jump since jump20).
def _s_part():
    s = SLOG.copy()
    for i in range(ND):
        st = STRAT[i]
        t = np.zeros(24)
        if 'shape14x2' in st: t += 2.0 * SH[14][i]
        if 'jump20' in st: t += TILT_JUMP[i]
        s[i] -= t * 2 * KREAL / BETA
    qs = BETA * s / (2 * KREAL)
    # r3 days with no S_hat log but the current live config running (since 2027-03-29): back out from fills
    miss = ~np.isfinite(qs).all(1) & (np.array(DAYS) >= '2027-03-29') & full
    est = NACT - TILT_LIVE
    boff = (HOUR >= 10) & (HOUR <= 13)
    est = np.where(boff & (NACT == 0), np.minimum(-TILT_LIVE, 0), est)
    qs[miss] = est[miss]
    known = np.isfinite(qs).all(1)
    return np.nan_to_num(qs), known, miss


QS, SKNOWN, SEST = _s_part()


def book(tilt, buyoff=True, night=True):
    q = np.clip(QS + tilt, -CAP, CAP)
    if night: q = np.where(HOUR < 6, 0.0, q)
    if buyoff: q = np.where((HOUR >= 10) & (HOUR <= 13) & (q > 0), 0.0, q)
    return q


Q_LIVE = book(TILT_LIVE)


def pnl(q, K=KREAL):
    yc = np.nan_to_num(Y) + K * NACT
    v = np.sum(q * (yc - K * q), 1)
    return pd.Series(np.where(full, v, np.nan), index=DAYS)


def inc(q, K=KREAL, delta_mid=0.0):
    """increment vs live; delta_mid adds +delta EUR/MWh to the 09-14 spread (midday edge decays by delta)."""
    yc = np.nan_to_num(Y) + K * NACT + np.where((HOUR >= 9) & (HOUR <= 14), delta_mid, 0.0)
    v = np.sum(q * (yc - K * q) - Q_LIVE * (yc - K * Q_LIVE), 1)
    return pd.Series(np.where(full, v, np.nan), index=DAYS)


def tstat(x):
    x = x.dropna(); return x.mean() / x.std() * np.sqrt(len(x)) if len(x) > 2 and x.std() > 0 else np.nan


def summary(x):
    """dict of the report numbers for a daily increment series."""
    x = x.dropna(); r3 = x[x.index >= '2026-11-23']; r2 = x[(x.index >= '2025-07-31') & (x.index < '2026-11-23')]
    hist = x[x.index < '2026-11-23']; h2324 = x[x.index < '2025-01-01']
    mid = r3.index[len(r3) // 2]
    a, b = r3[r3.index < mid], r3[r3.index >= mid]
    mon = r3.groupby(r3.index.str[:7]).mean()
    return dict(r3=r3.mean(), t_r3=tstat(r3), ex5=r3.sort_values().iloc[:-5].mean(), worst=r3.min(),
                h1=a.mean(), t_h1=tstat(a), h2=b.mean(), t_h2=tstat(b),
                mpos=f'{int((mon > 0).sum())}/{len(mon)}', mon=' '.join(f'{k[2:]}:{v/1e3:+.1f}' for k, v in mon.items()),
                r2=r2.mean(), t_r2=tstat(r2), hist=hist.mean(), t_hist=tstat(hist), t_2324=tstat(h2324),
                z=(tstat(hist) + tstat(r3)) / np.sqrt(2))
