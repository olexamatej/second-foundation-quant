"""DA-price-level trend as an INCREMENT over the current live book (bot/strategy.py @ e2fc631).

Live book proxy per hour (cap 180 everywhere, also for r2 and the archive, i.e. "the book we run now"):
  h 06-23: pre = 0.025/(2*0.0195)*S_hat + 2*shape14_h + 40*z*w(h),  w = 1 (00-11), 0.5 (12-17), 0
  h 00-05: pre = 20*z (jump-only night book)
  q = clip(pre, +-180); hours 10-13: q = 0 if q > 0 (BUY_OFF drops buys).
  shape14_h = mean(y_h - day mean y) over days D-15..D-2 (>=20 h/day, >=7 days); z = (mean provider wind fc
  D 00:00 - D-1 23:00 - 300)/2300.  Archive has no S_hat -> S = 0 there; r3 days after 2027-04-04 have no S_hat
  log -> S = 0 there too (base = shape + jump), flagged in the output.
Candidate: pre' = pre + o, o = M * frac, then the same clip and BUY_OFF.  Day PnL = sum_h q*y - K*q^2.
Increment = PnL(new) - PnL(base), K in {0.0195, 0.03}.

Signals (gate-legal: DA of D-1 and earlier is known at the D gate; no realised spread used):
  chg_d  mean_h DA(D-1) - mean_h DA(D-2)                    (day-level, flat over hours)
  dev_d  mean_h DA(D-1) - mean of daily means DA(D-31..D-2)  (day-level, flat)
  chg_h  DA_h(D-1) - DA_h(D-2)                               (per hour)
  dev_h  DA_h(D-1) - mean DA_h(D-31..D-2)                    (per hour)
frac = clip(signal / sd(signal over the previous 60 days), -1, 1); sign fixed in advance (+: DA up -> long),
as in research/lead180_trend.  Pre-registered grid: 4 signals x M in {cap/12, cap/6} x hours {00-23, 06-23}.
No other parameters were tried.
"""
import os, sys
import numpy as np, pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
H = pd.read_parquet(os.path.join(ROOT, 'data', 'e180_datrend', 'hours.parquet'))
CAP, KR = 180.0, 0.0195
BETA = 0.025 / (2 * KR)
H['seg'] = np.where(H.era == 'hist', 0, 1)          # never roll across the 2025-01..07 gap

# ---- daily pivots per segment
def piv(col):
    return H.pivot_table(index='day', columns='h', values=col, aggfunc='first', dropna=False) \
        .reindex(index=sorted(H.day.unique()), columns=range(24))
DA, Y, W = piv('da'), piv('y'), piv('wind')
days = pd.to_datetime(DA.index)
seg = pd.Series(H.groupby('day').seg.first().reindex(DA.index).values, index=DA.index)

def per_seg(f):
    """apply a function on each segment's daily frame/series separately and stitch back."""
    def g(X):
        return pd.concat([f(X[seg.values == s]) for s in (0, 1)]).reindex(X.index)
    return g

# calendar-contiguity check inside segments
for s in (0, 1):
    dd = days[seg.values == s]
    assert (np.diff(dd.values).astype('timedelta64[D]').astype(int) == 1).all(), 'gap in segment'

dam = DA.mean(axis=1)
sig_d = {
    'chg_d': per_seg(lambda s: s.shift(1) - s.shift(2))(dam),
    'dev_d': per_seg(lambda s: s.shift(1) - s.shift(2).rolling(30, min_periods=20).mean())(dam),
}
sig_h = {
    'chg_h': per_seg(lambda X: X.shift(1) - X.shift(2))(DA),
    'dev_h': per_seg(lambda X: X.shift(1) - X.shift(2).rolling(30, min_periods=20).mean())(DA),
}
def frac_d(s):
    sd = per_seg(lambda v: v.shift(1).rolling(60, min_periods=20).std())(s)
    return (s / sd).clip(-1, 1)
def frac_h(X):
    # sd of the hourly values over the previous 60 days (all hours pooled), from past days only
    sq = per_seg(lambda Z: (Z ** 2).mean(axis=1).shift(1).rolling(60, min_periods=20).mean())(X)
    mu = per_seg(lambda Z: Z.mean(axis=1).shift(1).rolling(60, min_periods=20).mean())(X)
    sd = np.sqrt((sq - mu ** 2).clip(lower=1e-9))
    return X.div(sd, axis=0).clip(-1, 1)
FR = {k: pd.DataFrame(np.repeat(frac_d(v).values[:, None], 24, 1), index=DA.index, columns=range(24))
      for k, v in sig_d.items()}
FR.update({k: frac_h(v) for k, v in sig_h.items()})

# ---- live book ingredients
R = Y.sub(Y.mean(axis=1), axis=0).where(Y.notna().sum(axis=1) >= 20, axis=0)
SH = per_seg(lambda X: X.shift(2).rolling(14, min_periods=7).mean())(R).fillna(0.0)
jump = (W[0] - per_seg(lambda s: s.shift(1))(W[23]) - 300.0) / 2300.0
jz = jump.fillna(0.0)
S = piv('s')
hrs = np.arange(24)
wj = np.where(hrs < 12, 1.0, np.where(hrs < 18, 0.5, 0.0))
night = hrs < 6
pre_day = BETA * S.fillna(0.0).values + 2.0 * SH.values + 40.0 * jz.values[:, None] * wj[None, :]
pre = np.where(night[None, :], 20.0 * jz.values[:, None], pre_day)
era = H.groupby('day').era.first().reindex(DA.index)
shat_ok = S.notna().sum(axis=1).reindex(DA.index) > 0
yv = Y.values
valid = (Y.notna().sum(axis=1) == 24).values

def book(p):
    q = np.clip(p, -CAP, CAP)
    q[:, 10:14] = np.where(q[:, 10:14] > 0, 0.0, q[:, 10:14])
    return q
def daypnl(q, K):
    return np.nansum(q * yv - K * q * q, axis=1)
QB = book(pre)

def stats(s):
    s = s.dropna(); n = len(s)
    if n < 5:
        return dict(n=n, mean=np.nan, t=np.nan, ex5=np.nan, worst=np.nan)
    return dict(n=n, mean=s.mean(), t=s.mean() / s.std(ddof=1) * np.sqrt(n), ex5=s.sort_values().iloc[:-5].sum(),
                worst=s.min())

def run(sig, M, hours, K):
    o = M * FR[sig].fillna(0.0).values
    if hours == '06-23':
        o = np.where(night[None, :], 0.0, o)
    d = pd.Series(daypnl(book(pre + o), K) - daypnl(QB, K), index=DA.index)[valid]
    return d

def tsum(d):
    return {k: stats(d[era[d.index] == k]) for k in ('hist', 'r2', 'r3')}

# ---- signal-level checks
out = []
P = lambda *a: out.append(' '.join(str(x) for x in a))
ym = Y.mean(axis=1)
P('rows: days', len(DA), ' valid', valid.sum(), ' r3 valid days', int((valid & (era == 'r3').values).sum()),
  ' r3 days w/o S_hat log (S=0)', int(((era == 'r3') & ~shat_ok).values[valid].sum()))
P('\n== signal level: corr(day signal, day mean spread) t by era (t = r*sqrt(n-2)/sqrt(1-r^2))')
for k in ['chg_d', 'dev_d']:
    row = [k]
    for e in ['hist', 'r2', 'r3']:
        m = (era == e).values & valid
        a = pd.concat([sig_d[k][m], ym[m]], axis=1).dropna(); r = a.corr().iloc[0, 1]; n = len(a)
        row.append(f'{e} r {r:+.3f} t {r*np.sqrt(n-2)/np.sqrt(1-r*r):+.2f}')
    P(*row)
P('\n== hourly: corr(signal_h, y_h) and corr(signal_h - day mean, y_h - day mean)')
for k in ['chg_h', 'dev_h']:
    row = [k]
    X = sig_h[k]
    for e in ['hist', 'r2', 'r3']:
        m = (era == e).values & valid
        a = pd.DataFrame(dict(x=X[m].stack(), y=Y[m].stack())).dropna()
        b = pd.DataFrame(dict(x=X[m].sub(X[m].mean(axis=1), axis=0).stack(), y=R[m].stack())).dropna()
        row.append(f'{e} raw {a.corr().iloc[0,1]:+.3f} within-day {b.corr().iloc[0,1]:+.3f}')
    P(*row)
P('\n== overlap with the live book (r2+r3 with S_hat, hours 06-23)')
m = (era != 'hist').values & shat_ok.values & valid
Sd = S[m]
for k in FR:
    F = FR[k][m]
    a = pd.DataFrame(dict(f=F.loc[:, 6:].stack(), s=Sd.loc[:, 6:].stack(), sh=SH[m].loc[:, 6:].stack())).dropna()
    dd = pd.DataFrame(dict(f=F.mean(axis=1), s=Sd.loc[:, 6:].mean(axis=1), j=jump[m], qb=pd.Series(QB[m].mean(axis=1), index=F.index))).dropna()
    P(f'{k}: hourly corr(frac,S_hat) {a.f.corr(a.s):+.3f}  corr(frac,shape) {a.f.corr(a.sh):+.3f} | day corr(frac,S_hat mean) '
      f'{dd.f.corr(dd.s):+.3f}  corr(frac,jump z) {dd.f.corr(dd.j):+.3f}  corr(frac, base book day-mean q) {dd.f.corr(dd.qb):+.3f}')

# ---- increment grid
P('\n== increment over live book, EUR/day (t). hist = 2023-24 at 180-MW scale (no S_hat), r2 at cap 180 (proxy), r3 live')
rows = []
for K in (0.0195, 0.03):
    for sig in FR:
        for M in (CAP / 12, CAP / 6):
            for hours in ('00-23', '06-23'):
                d = run(sig, M, hours, K)
                T = tsum(d)
                r3 = d[era[d.index] == 'r3']; mo = r3.groupby(r3.index.str[:7]).mean()
                hi = d[era[d.index] == 'hist']; hmo = hi.groupby(hi.index.str[:7]).sum()
                half = len(r3) // 2
                z = (T['hist']['t'] + T['r3']['t']) / np.sqrt(2)
                same = np.sign(T['hist']['t']) == np.sign(T['r3']['t'])
                tierA = T['hist']['t'] >= 2 and T['r3']['mean'] >= 0 and T['r3']['ex5'] > 0
                tierB = same and z >= 2
                rows.append(dict(K=K, sig=sig, M=M, hours=hours,
                                 hist=T['hist']['mean'], hist_t=T['hist']['t'], hist_mpos=f"{(hmo>0).sum()}/{len(hmo)}",
                                 r2=T['r2']['mean'], r2_t=T['r2']['t'],
                                 r3=T['r3']['mean'], r3_t=T['r3']['t'], r3_ex5=T['r3']['ex5'], r3_worst=T['r3']['worst'],
                                 r3_h1=r3.iloc[:half].mean(), r3_h2=r3.iloc[half:].mean(), r3_mpos=f"{(mo>0).sum()}/{len(mo)}",
                                 z=z, tier='A' if tierA else 'B' if tierB else '-',
                                 **{f'm{k[2:]}': v for k, v in mo.items()}))
G = pd.DataFrame(rows)
pd.set_option('display.width', 320); pd.set_option('display.max_columns', 60)
P(G.assign(K=G.K.map(lambda v: f'{v:.4f}')).round(1).to_string(index=False))
G.to_csv(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'grid.csv'), index=False)

# r3 restricted to days with an S_hat log (exact base book), K 0.0195
P('\n== r3 only on days with S_hat log (<= 2027-04-04) vs days after (S=0 base), K 0.0195')
for sig in FR:
    for M in (CAP / 12, CAP / 6):
        d = run(sig, M, '00-23', KR); r3 = d[era[d.index] == 'r3']
        a = stats(r3[shat_ok[r3.index]]); b = stats(r3[~shat_ok[r3.index]])
        P(f'{sig} M{M:.0f}: with-log {a["mean"]:+.0f} (t {a["t"]:+.2f}, n {a["n"]})  after {b["mean"]:+.0f} (t {b["t"]:+.2f}, n {b["n"]})')

# r2 by half (2025 / 2026) and placebo for the best day-level cells
P('\n== r2 halves and day-shuffle placebo (500 perms of the daily frac within era), K 0.0195, 00-23')
rng = np.random.default_rng(0)
for sig in FR:
    M = CAP / 6
    d = run(sig, M, '00-23', KR); r2 = d[era[d.index] == 'r2']
    a, b = stats(r2[r2.index < '2026-01-01']), stats(r2[r2.index >= '2026-01-01'])
    P(f'{sig} M30: r2 2025 {a["mean"]:+.0f} (t {a["t"]:+.2f})  r2 2026 {b["mean"]:+.0f} (t {b["t"]:+.2f})')

P('\n== new out-of-sample days after research/lead180_trend (r3 2027-03-03..), K 0.0195, 00-23')
for sig in FR:
    for M in (CAP / 12, CAP / 6):
        d = run(sig, M, '00-23', KR); r3 = d[(era[d.index] == 'r3') & (d.index >= '2027-03-03')]
        a = stats(r3)
        P(f'{sig} M{M:.0f}: {a["mean"]:+.0f} EUR/d (t {a["t"]:+.2f}, n {a["n"]}, ex5 {a["ex5"]:+.0f}, pos days {(r3>0).mean():.2f})')
P('\n== day-shuffle placebo: permute the frac matrix rows (days) within era, 500 perms, M15 00-23 K 0.0195; p = share >= real')
for sig in FR:
    real = run(sig, CAP / 12, '00-23', KR)
    Fsave = FR[sig].copy(); res = {e: [] for e in ('hist', 'r2', 'r3')}
    for i in range(500):
        Fp = Fsave.copy()
        for e in ('hist', 'r2', 'r3'):
            idx = np.where((era == e).values)[0]
            Fp.iloc[idx] = Fsave.iloc[rng.permutation(idx)].values
        FR[sig] = Fp
        dp = run(sig, CAP / 12, '00-23', KR)
        for e in res: res[e].append(dp[era[dp.index] == e].mean())
    FR[sig] = Fsave
    P(sig, ' '.join(f'{e} real {real[era[real.index]==e].mean():+.0f} p {np.mean(np.array(res[e]) >= real[era[real.index]==e].mean()):.3f}' for e in res))
print('\n'.join(out))
open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'out_evaluate.txt'), 'w').write('\n'.join(out) + '\n')
