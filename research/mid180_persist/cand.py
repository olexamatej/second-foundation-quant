"""Increment tests over the current live book, plus how the live shape tilt and BUY_OFF 10-13 did after go-live.
Proxy: dPnL_d = sum_h dq*s - K*((q0+dq)^2 - q0^2), q0 = our actual hourly net (krejzac; 0 where flat/unknown, 0 before r2).
K = 0.0195 (also 0.03). All signals gate-legal: trailing windows end at D-2 (shift 2 rows), solar shape from gate forecasts.
Every candidate leaves 00-05 UTC alone (NIGHT_OFF; the night jump is a separate thread).
Live windows from runs/live/shat_final.jsonl labels: nobuy10-13 from 2027-02-22, shape14x2 03-08..03-10 and from 03-19,
jump20 from 03-29; bot on the VM from 04-05 (krejzac settled through 04-13)."""
import os, json, numpy as np, pandas as pd
R = os.path.join(os.path.dirname(__file__), '..', '..')
X = pd.read_parquet(os.path.join(R, 'data', 'mid180_persist', 'hourly.parquet'))
X = X[X.groupby('day').h.transform('count') == 24].copy()
X['rel'] = X.spread - X.groupby('day').spread.transform('mean')
X['res'] = X.c_residual - X.groupby('day').c_residual.transform('mean')
X['ss'] = (X.solar_fc - X.groupby('day').solar_fc.transform('mean')) / 1000
days = sorted(X.day.unique())
P = lambda c: X.pivot(index='day', columns='h', values=c).reindex(days)
S, REL, RES, SS = P('spread'), P('rel'), P('res'), P('ss').fillna(0)
Q0 = P('our_net').fillna(0)
DAY = pd.Series(np.zeros(len(days), int), index=days)
NIGHT = np.zeros(24, bool); NIGHT[:6] = True
sh14 = REL.shift(2).rolling(14, min_periods=7).mean().fillna(0)
res14 = RES.shift(2).rolling(14, min_periods=7).mean().fillna(0)
# S_hat: r1/r2 from shat_full (s_final), r2/r3 live from shat_final (logged = traded input; after 03-08 it includes the tilt)
SH = pd.DataFrame(np.nan, index=days, columns=range(24)); TILT_IN = pd.Series(False, index=days)
sf = pd.read_parquet(os.path.join(R, 'data', 'shat_full.parquet'))
sf['h'] = pd.to_datetime(sf.delivery_utc).dt.hour
for (d, h), v in sf.set_index(['day', 'h']).s_final.items():
    if d in SH.index: SH.at[d, h] = v
for l in open(os.path.join(R, 'runs', 'live', 'shat_final.jsonl')):
    r = json.loads(l)
    if r['day'] not in SH.index: continue
    for p, s in zip(r['products'], r['s_hat']):
        SH.at[r['day'], int(p[11:13])] = s
    TILT_IN[r['day']] = 'shape14' in (r.get('strategy') or '')
QPRE = 0.025 * SH / 0.039  # beta sizing, before drop_buys; already includes the tilt on days TILT_IN
QPRE = QPRE.where(np.repeat(TILT_IN.values[:, None], 24, 1), QPRE + 2 * sh14)


def per(d):
    return 'hist' if d < '2025-01-01' else 'r1' if d < '2025-07-31' else 'r2' if d < '2026-11-23' else 'r3'


PER = pd.Series([per(d) for d in days], index=days)


def pnl(dq, K):
    dq = pd.DataFrame(np.where(NIGHT[None, :], 0, dq), index=days, columns=range(24))
    v = (dq * S).sum(1, min_count=1) - K * ((Q0 + dq) ** 2 - Q0 ** 2).sum(1)
    return v.where(dq.abs().sum(1) > 0)


def t(v):
    v = v.dropna(); return v.mean() / v.std() * np.sqrt(len(v)) if len(v) > 2 else np.nan


def f(v):
    v = v.dropna(); return f'{v.mean():+7.0f}({t(v):+4.1f},{len(v)})' if len(v) else '      n/a'


def report(name, dq, rule, out):
    for K in (0.0195, 0.03):
        x = pnl(dq, K)
        r3 = x[PER == 'r3'].dropna(); hist = x[PER == 'hist'].dropna(); pre = x[PER != 'r3'].dropna()
        A = r3[r3.index < '2027-02-01']; B = r3[r3.index >= '2027-02-01']
        mon = r3.groupby(r3.index.str[:7])
        hm = r3.groupby(r3.index.str[:7] + np.where(r3.index.str[8:10].astype(int) <= 15, 'a', 'b'))
        ex5 = r3.sort_values().iloc[:-5].mean() if len(r3) > 10 else np.nan
        th = t(hist) if len(hist) > 30 else t(pre)
        z = (th + t(r3)) / np.sqrt(2)
        tierA = th >= 2 and r3.mean() >= 0 and ex5 > 0
        tierB = np.sign(th) == np.sign(t(r3)) and z >= 2
        live = x[(x.index >= '2027-03-19') & (PER == 'r3')]
        print(f'{name} K={K}: hist {f(hist)} r1 {f(x[PER=="r1"])} r2 {f(x[PER=="r2"])} r3 {f(r3)} | A(11-01) {f(A)} B(02-04) {f(B)}'
              f' | ex-top5 {ex5:+.0f} | z {z:+.2f} | after 03-19 {f(live)}')
        print('   months ' + ' '.join(f'{k}:{v.mean():+.0f}' for k, v in mon) + ' | months+ ' +
              f'{sum(v.mean() > 0 for _, v in mon)}/{mon.ngroups} halves+ {sum(v.mean() > 0 for _, v in hm)}/{hm.ngroups}')
        if K == 0.0195:
            out.append(dict(name=name, rule=rule, hist_t=round(th, 2), incr_r3_eur_d=round(r3.mean()), incr_r3_t=round(t(r3), 2),
                            ex_top5=round(ex5), months_positive=f'{sum(v.mean() > 0 for _, v in mon)}/{mon.ngroups} months, '
                            f'{sum(v.mean() > 0 for _, v in hm)}/{hm.ngroups} half-months', A=round(A.mean()), B=round(B.mean()),
                            t_B=round(t(B), 2), z=round(z, 2), tierA=tierA, tierB=tierB))


out = []
print('=== live components (what the live book holds), proxy value')
report('L1 live shape14x2 itself', 2 * sh14, '+2 MW per EUR of 14d hour shape ending D-2 (live)', out)
buys = QPRE.clip(lower=0).where(np.isin(np.arange(24), range(10, 14))[None, :].repeat(len(days), 0), 0).fillna(0)
report('L2 restore buys 10-13 (= -BUY_OFF)', buys, 'add back the buys at 10-13 that BUY_OFF drops (needs S_hat: r1/r2 to 2026-02-17, r3 live)', out)
print('\n=== increments over the live book')
report('E1 residual-shape tilt x2', 2 * res14, '+2 MW per EUR of 14d mean residual (non-fundamental) hour shape, D-2', out)
report('E2 swap spread shape -> residual shape', 2 * res14 - 2 * sh14, 'replace shape14x2 by residual-shape14x2', out)
Xs = (SS * S).sum(1)
for L in (28,):
    sg = np.sign(Xs.shift(2).rolling(L, min_periods=5).mean()).fillna(0)
    report(f'C5 solar_adapt L={L} c=10', 10 * SS.mul(sg, axis=0), '±10 MW per GW solar shape, sign of trailing 28d solar-shape PnL (D-2)', out)
report('C1 static solar-peak short c=10', -10 * SS, '-10 MW per GW solar shape (reference, known hist-negative)', out)
sh7 = REL.shift(2).rolling(7, min_periods=5).mean().fillna(0)
report('S7 faster shape (7d instead of 14d)', 2 * sh7 - 2 * sh14, 'replace shape14x2 by shape7x2 (adapts faster to a fading effect)', out)
pd.DataFrame(out).to_csv(os.path.join(os.path.dirname(__file__), 'out_cand.csv'), index=False)

# live check on actual fills: our realised PnL by block, before/after go-live
print('\n=== actual own PnL (q_actual * spread, impact already in price) by block, EUR/day')
own = (Q0 * S)
for a, b, lab in (('2026-11-23', '2027-02-22', 'pre-nobuy r3'), ('2027-02-22', '2027-03-19', 'nobuy, no shape'),
                  ('2027-03-19', '2027-04-14', 'nobuy+shape(+jump)')):
    m = (np.array(days) >= a) & (np.array(days) < b)
    o = own[m]
    print(f'{lab:22s} n{m.sum():3d} total {f(o.sum(1))} 06-09 {f(o[[6,7,8,9]].sum(1))} 10-13 {f(o[[10,11,12,13]].sum(1))}'
          f' 14-17 {f(o[[14,15,16,17]].sum(1))} 18-23 {f(o[[18,19,20,21,22,23]].sum(1))}  mean net 10-13 {Q0[m][[10,11,12,13]].values.mean():+.1f} MW')

print('\n=== sizing / combination checks (K=0.0195 rows only shown in README)')
sg28 = np.sign(Xs.shift(2).rolling(28, min_periods=5).mean()).fillna(0)
for c in (1, 4):
    report(f'E1 residual-shape tilt x{c}', c * res14, f'+{c} MW per EUR of residual shape14', [])
report('E1x2 + C5 together', 2 * res14 + 10 * SS.mul(sg28, axis=0), 'both increments at once', [])
e1 = pnl(2 * res14, 0.0195); c5 = pnl(10 * SS.mul(sg28, axis=0), 0.0195); l1 = pnl(2 * sh14, 0.0195)
m = PER == 'r3'
print('r3 day-PnL corr: E1~C5', round(e1[m].corr(c5[m]), 2), ' E1~L1', round(e1[m].corr(l1[m]), 2), ' C5~L1', round(c5[m].corr(l1[m]), 2))
