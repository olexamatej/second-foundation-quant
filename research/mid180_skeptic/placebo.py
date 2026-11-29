"""(1) Multiple testing. Stat = per-day mean of (spread - day mean) over a contiguous window, t over days.
Family = all single hours + all contiguous non-wrapping windows of 4, 5, 6 h (24+21+20+19 = 84 tests).
Nulls: (a) day sign-flip of the whole 24-h deviation vector (H0: zero mean shape; keeps intraday correlation);
(b) day-block bootstrap (7-day blocks) CI of the 09-14 mean; (c) empirical regime null: every 147-day block of
2023..r2 (step 15 d), max |t| over the same family -> how often does history show an r3-sized extreme somewhere?
(d) forward test: does the trailing (lag 2) window mean predict the next day's window mean, per period."""
import sys, os, numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import DV, PER, days, trail, tstat
WIN = [(h, h + 1) for h in range(24)] + [(a, a + L) for L in (4, 5, 6) for a in range(0, 25 - L)]
def tmat(X):
    """X: days x 24 -> t for each window."""
    M = np.stack([X[:, a:b].mean(1) for a, b in WIN], 1)
    return M.mean(0) / M.std(0, ddof=1) * np.sqrt(len(M))
r3 = DV[PER == 'r3'].values; n = len(r3)
t = tmat(r3); i9 = WIN.index((9, 15))
order = np.argsort(t)
print(f'r3 days {n}. t(09-14) = {t[i9]:.2f}; rank of 09-14 by t among {len(WIN)} windows: {list(order).index(i9) + 1}')
print('most negative 6:', [(f'{WIN[k][0]:02d}-{WIN[k][1]-1:02d}', round(t[k], 2)) for k in order[:6]])
print('most positive 4:', [(f'{WIN[k][0]:02d}-{WIN[k][1]-1:02d}', round(t[k], 2)) for k in order[-4:]])
rng = np.random.default_rng(1); B = 4000
mx = np.empty(B)
for b in range(B):
    mx[b] = np.abs(tmat(r3 * rng.choice([-1, 1], n)[:, None])).max()
print(f'(a) sign-flip null, family-wise max|t|: 95% {np.quantile(mx, .95):.2f}, 99% {np.quantile(mx, .99):.2f}; '
      f'p_FW(09-14) = {(mx >= abs(t[i9])).mean():.4f}; windows passing FW 5%: {(np.abs(t) > np.quantile(mx, .95)).sum()}')
m9 = r3[:, 9:15].mean(1); bs = []
for b in range(B):
    st = rng.integers(0, n - 7, n // 7 + 1); idx = np.concatenate([np.arange(s, s + 7) for s in st])[:n]; bs.append(m9[idx].mean())
print(f'(b) 09-14 mean {m9.mean():.2f} EUR/MWh, 7-day block bootstrap 95% CI [{np.quantile(bs, .025):.2f}, {np.quantile(bs, .975):.2f}], '
      f'P(mean>=0) {np.mean(np.array(bs) >= 0):.4f}')
pre = DV[PER != 'r3']; pd_ = list(pre.index); res = []
for s in range(0, len(pd_) - n, 15):
    X = pre.iloc[s:s + n].values; tt = tmat(X); res.append((pd_[s], np.abs(tt).max(), tt[i9]))
R = pd.DataFrame(res, columns=['start', 'maxabs', 't0914'])
print(f'(c) {len(R)} historical {n}-day blocks: max|t| over family median {R.maxabs.median():.2f}, 90% {R.maxabs.quantile(.9):.2f}, '
      f'max {R.maxabs.max():.2f}; share with max|t| >= r3 09-14 |t| {abs(t[i9]):.2f}: {(R.maxabs >= abs(t[i9])).mean():.2f}; '
      f't(09-14) hist blocks range [{R.t0914.min():.2f}, {R.t0914.max():.2f}], share <= -2: {(R.t0914 <= -2).mean():.2f}')
print('   most extreme historical blocks:', R.sort_values('maxabs').tail(3).round(2).values.tolist())
print('(d) forward: corr(trailing L-day 09-14 mean ending D-2, day-D 09-14 mean) and hit rate of its sign')
M = DV.iloc[:, 9:15].mean(1)
for L in (7, 14, 28):
    tr = trail(M.to_frame(), L)[0]
    for p in ('2023', '2024', 'r1', 'r2', 'r3'):
        k = (PER == p) & tr.notna()
        c = np.corrcoef(tr[k], M[k])[0, 1]; hit = (np.sign(tr[k]) == np.sign(M[k])).mean()
        pnl = -np.sign(tr[k]) * -M[k]  # placeholder sign below
        print(f'   L={L:2d} {p:4s} n={k.sum():3d} corr {c:+.3f} hit {hit:.2f} mean target {M[k].mean():+6.2f} mean trail {tr[k].mean():+6.2f}')
print('(e) persistence at the decision horizon: trailing T-day 09-14 mean vs the NEXT 100-day mean, all days 2023..r3, step 10 d')
for Tn in (60, 160):
    tr = M.rolling(Tn).mean(); fw = M[::-1].rolling(100).mean()[::-1].shift(-1)
    k = tr.notna() & fw.notna(); idx = np.arange(len(M))[k.values][::10]
    a, b = tr.iloc[idx], fw.iloc[idx]
    neg = a < -5
    print(f'   T={Tn}: n={len(idx)} corr {np.corrcoef(a, b)[0,1]:+.2f}; same sign {(np.sign(a)==np.sign(b)).mean():.2f}; '
          f'when trailing < -5 EUR (n={neg.sum()}): next-100 mean {b[neg].mean():+.1f}, share next-100 < 0 {(b[neg] < 0).mean():.2f}')
