"""C2 solar_adapt as an overlay on the CURRENT live book (bot/strategy.py on master, e2fc631).

PRE-REGISTERED PRIMARY (fixed before any result was looked at): cs = 10 MW per GW of solar shape, L = 28, lag 2 days,
overlay added at every hour the live book trades (incl. the 00-05 jump-only night book), BUY_OFF 10-13 applied after
netting, cap 180 per side, K = 0.02. Secondary grid: cs {5,10,15} x L {14,28,56}, K {0.0087,0.02,0.028}.

Live book per hour h of day D (cap 180 in every era, i.e. the 60 MW era is re-scored at 180):
  h in 06-23: q = clip(QS + 2*shape14_h + 40*z*w(h), +-180), then 0 if q > 0 and h in 10-13
  h in 00-05: q = clip(20*z, +-180)          (z = midnight wind jump, w = 1 / .5 / 0 for <12 / 12-17 / 18+)
  QS = beta-0.025 S_hat leg: logged S_hat with the then-live tilt removed; where no log exists (2027-04-05..), backed out
  of the actual fills (as research/mid180_size/lib.py).
Overlay: dq_h = cs * SS_h * sign(mean of XS over days D-L-1..D-2 (calendar rows, >=5 present)),
  SS_h = (provider-mean solar fc_h - day mean)/1000 [GW], from the gate brief forecasts (VM analysis = brief forecasters).
  XS_d = sum_h SS_dh * spread_dh (PnL of 1 MW/GW of solar shape on settled day d).
Gate legality: SS uses only D's gate brief forecasts; XS rows end at D-2 (fully settled before gate D-1 12:00).
PnL proxy (as mid180_size): sum_h Q*(y_clean - K*Q), y_clean = y + K*n_act. Increment = PnL(live+overlay) - PnL(live).
Crowd stress: own/crowd slope K x1.7 and x2.5, plus a midday-edge decay delta added to 09-14 spreads.
No curve re-clear for r3 (local DA curves stop 2026-12-02); see README."""
import os, sys, json, re, numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.join(HERE, '..', '..')
DATA = os.path.join(REPO, 'data', 'solar_peak_verify')


def panel():
    P = pd.read_parquet(os.path.join(REPO, 'data', 'mid180_size', 'panel.parquet'))
    P = P[P.day < '2027-04-01']
    d = pd.read_csv(os.path.join(DATA, 'r3_2027-04-01_vm.csv'))
    t = pd.to_datetime(d.delivery_utc, utc=True)
    N = pd.DataFrame({'day': t.dt.strftime('%Y-%m-%d'), 'h': t.dt.hour, 'y': d['market.spread_eur_mwh'],
                      'solar_fc': [np.mean(json.loads(x)) for x in d['forecasts.solar.forecasters_mw']],
                      'wind_fc': [np.mean(json.loads(x)) for x in d['forecasts.wind.forecasters_mw']],
                      'n_act': d['team.net_energy_mwh'].fillna(0.0), 'src': 'r3vm2', 's_logged': np.nan,
                      'strategy': d.strategy})
    N = N.dropna(subset=['y'])
    P = pd.concat([P, N], ignore_index=True).sort_values(['day', 'h']).reset_index(drop=True)
    return P


P = panel()
DAYS = pd.date_range(P.day.min(), P.day.max(), freq='D').strftime('%Y-%m-%d').tolist()
DI = {d: i for i, d in enumerate(DAYS)}; ND = len(DAYS); DARR = np.array(DAYS)


def arr(col):
    a = np.full((ND, 24), np.nan); a[P.day.map(DI).values, P.h.values] = P[col].values.astype(float); return a


Y = arr('y'); NACT = np.nan_to_num(arr('n_act')); SOL = arr('solar_fc'); WIND = arr('wind_fc'); SLOG = arr('s_logged')
STRAT = pd.Series(P.groupby('day').strategy.first()).reindex(DAYS).fillna('').values
FULL = np.isfinite(Y).sum(1) == 24
HOUR = np.arange(24)[None, :]; CAP = 180.0; BETA, KREAL = 0.025, 0.0195
REL = Y - np.nanmean(Y, 1, keepdims=True); REL[np.isfinite(Y).sum(1) < 20] = np.nan


def shape(N):
    out = np.zeros((ND, 24)); ok = np.isfinite(REL).all(1); R = np.where(ok[:, None], REL, 0.0)
    cs = np.vstack([np.zeros((1, 24)), np.cumsum(R, 0)]); cc = np.concatenate([[0], np.cumsum(ok)])
    for i in range(ND):
        a, b = max(0, i - N - 1), i - 1
        if b > a and cc[b] - cc[a] >= max(5, N // 2): out[i] = (cs[b] - cs[a]) / (cc[b] - cc[a])
    return out


Z = np.zeros(ND)
for i in range(1, ND):
    a, b = WIND[i, 0], WIND[i - 1, 23]
    if np.isfinite(a) and np.isfinite(b): Z[i] = (a - b - 300.0) / 2300.0
JW = np.where(HOUR < 12, 1.0, np.where(HOUR < 18, 0.5, 0.0))
SH14 = shape(14)
NIGHT = HOUR < 6


def tilt(jump, shape_c=2.0):
    return shape_c * SH14 + jump * Z[:, None] * JW


def _qs():
    s = SLOG.copy(); act = np.zeros((ND, 24))
    for i in range(ND):
        st = STRAT[i]; m = re.search(r'-jump(\d+)', st); j = float(m.group(1)) if m else 0.0
        t = (2.0 * SH14[i] if 'shape14x2' in st else 0.0) + j * Z[i] * JW[0]
        act[i] = t; s[i] -= t * 2 * KREAL / BETA
    qs = BETA * s / (2 * KREAL)
    miss = ~np.isfinite(qs).all(1) & (DARR >= '2027-03-29') & FULL
    est = NACT - act
    boff = (HOUR >= 10) & (HOUR <= 13)
    est = np.where(boff & (NACT == 0), np.minimum(-act, 0), est)
    est = np.where(NIGHT, 0.0, est)
    qs[miss] = est[miss]
    return np.nan_to_num(qs), miss


QS, QS_EST = _qs()


def book(extra=0.0, shape_c=2.0, buyoff=True):
    day = np.clip(QS + tilt(40.0, shape_c) + extra, -CAP, CAP)
    night = np.clip(20.0 * Z[:, None] + extra, -CAP, CAP)
    q = np.where(NIGHT, night, day)
    if buyoff: q = np.where((HOUR >= 10) & (HOUR <= 13) & (q > 0), 0.0, q)
    return q


SS = np.nan_to_num((SOL - np.nanmean(SOL, 1, keepdims=True)) / 1000.0)
XS = np.where(np.isfinite(SOL).all(1) & FULL, np.nansum(SS * np.nan_to_num(Y), 1), np.nan)


def sign(L, lag=2):
    return np.sign(pd.Series(XS).shift(lag).rolling(L, min_periods=5).mean().fillna(0).values)[:, None]


def overlay(cs, L, lag=2):
    return cs * SS * sign(L, lag)


def inc(q, q0, K, delta=0.0):
    yc = np.nan_to_num(Y) + KREAL * NACT + np.where((HOUR >= 9) & (HOUR <= 14), delta, 0.0)
    v = np.sum(q * (yc - K * q) - q0 * (yc - K * q0), 1)
    return pd.Series(np.where(FULL, v, np.nan), index=DAYS)


def t_(x):
    x = x.dropna(); return x.mean() / x.std() * np.sqrt(len(x)) if len(x) > 2 and x.std() > 0 else np.nan


R3_0 = '2026-11-23'


def summ(x):
    x = x.dropna(); r3 = x[x.index >= R3_0]; pre = x[x.index < R3_0]
    r2 = x[(x.index >= '2025-07-31') & (x.index < R3_0)]; h = x[x.index < '2025-01-01']
    r2a, r2b = r2[r2.index < '2026-01-01'], r2[r2.index >= '2026-01-01']
    mid = r3.index[len(r3) // 2]; a, b = r3[r3.index < mid], r3[r3.index >= mid]
    mon = r3.groupby(r3.index.str[:7]).mean(); live = r3[r3.index >= '2027-04-21']
    return dict(r3=r3.mean(), t_r3=t_(r3), ex5=r3.sort_values().iloc[:-5].mean(), worst=r3.min(),
                t_h1=t_(a), t_h2=t_(b), mpos=f'{int((mon > 0).sum())}/{len(mon)}',
                mon=' '.join(f'{k[2:]}:{v / 1e3:+.1f}' for k, v in mon.items()),
                r2a=r2a.mean(), t_r2a=t_(r2a), r2b=r2b.mean(), t_r2b=t_(r2b), t_2324=t_(h), pre=pre.mean(), t_pre=t_(pre),
                z=(t_(pre) + t_(r3)) / np.sqrt(2), live_cfg=live.mean(), n_live=len(live), n_r3=len(r3), r3_end=r3.index.max())


if __name__ == '__main__':
    pd.set_option('display.width', 300); pd.set_option('display.max_columns', 40); pd.set_option('display.max_colwidth', 80)
    Q0 = book()
    print(f'days {DAYS[0]}..{DAYS[-1]}; full r3 days {int((FULL & (DARR >= R3_0)).sum())}, last full {sorted(DARR[FULL])[-1]}; '
          f'QS backed out of fills on {int(QS_EST.sum())} days')
    rows = []
    def run(name, q, q0=Q0, Ks=(0.0087, 0.02, 0.028), deltas=(0.0,)):
        for K in Ks:
            for dl in deltas:
                s = summ(inc(q, q0, K, dl)); s.update(name=name, K=K, delta=dl); rows.append(s)
    # primary
    run('PRIMARY cs10 L28', book(overlay(10, 28)), Ks=(0.0087, 0.02, 0.028, 0.02 * 1.7, 0.02 * 2.5), deltas=(0.0,))
    run('PRIMARY cs10 L28', book(overlay(10, 28)), Ks=(0.02,), deltas=(5.0, 10.0))
    for cs in (5, 10, 15):
        for L in (14, 28, 56):
            if (cs, L) != (10, 28): run(f'cs{cs} L{L}', book(overlay(cs, L)), Ks=(0.02, 0.034, 0.05))
    # lookahead check: lag 0 (uses D itself) should look much better if the machinery leaks; lag 2 is the legal one
    run('LEAK-CHECK cs10 L28 lag0', book(overlay(10, 28, lag=0)), Ks=(0.02,))
    run('cs10 L28 lag3', book(overlay(10, 28, lag=3)), Ks=(0.02,))
    # overlap with the live shape tilt: C2 on a book without shape14x2, vs C2 on the live book
    Q0ns = book(shape_c=0.0)
    run('OVERLAP C2 over live-minus-shape', book(overlay(10, 28), shape_c=0.0), q0=Q0ns, Ks=(0.02,))
    run('OVERLAP shape14x2 over live-minus-shape', Q0, q0=Q0ns, Ks=(0.02,))
    run('OVERLAP shape+C2 over live-minus-shape', book(overlay(10, 28)), q0=Q0ns, Ks=(0.02,))
    G = pd.DataFrame(rows)
    G.to_csv(os.path.join(HERE, 'out_score.csv'), index=False)
    cols = ['name', 'K', 'delta', 'r3', 't_r3', 'ex5', 'worst', 't_h1', 't_h2', 'mpos', 'r2a', 't_r2a', 'r2b', 't_r2b',
            't_2324', 'pre', 't_pre', 'z', 'live_cfg', 'n_r3', 'r3_end']
    print(G[cols].round(2).to_string(index=False))
    print('\nPRIMARY months:', G.iloc[1]['mon'])
    sg = sign(28)[:, 0]; r3 = DARR >= R3_0
    print('sign L28 in r3: short days', int((sg[r3] < 0).sum()), 'long', int((sg[r3] > 0).sum()), 'zero', int((sg[r3] == 0).sum()))
    d = book(overlay(10, 28)) - Q0
    print('mean |dq| r3 (MW/h) by hour:', ' '.join(f'{h}:{v:.0f}' for h, v in enumerate(np.abs(d[r3]).mean(0))))
    print('mean net 09-14 r3: live %.1f, +C2 %.1f' % (Q0[r3][:, 9:15].mean(), book(overlay(10, 28))[r3][:, 9:15].mean()))
