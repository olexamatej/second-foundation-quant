"""Fresh-data re-check of four earlier edge candidates as increments over the ACTUAL live book (our filled net).

Panel: krejzac mirror (2025-01-01..2027-06-28: spread, DA, driver components, our net) overlaid by the VM r3 analysis
(data/opp180_dachg/r3_*.json, fetch.py; also solar provider forecasts, and settled days to 06-30). Pre-r3 solar
forecasts from data/lead180_reverse/allhours.parquet (for the trailing solar-sign start-up only).

Increment for a candidate overlay dq (MW per product), base n = our actual filled net, y = observed spread (contains
our own impact):  q1 = clip(n + dq, +-180),  d = q1 - n,  inc = sum_h d*(y + K n) - K*(q1^2 - n^2)
                                                                = sum_h d*y - K*d*(n + q1)... (= d*y - K*d*n - K*d*q1 + K*d*n)
i.e. book PnL q*(y_clean - K q) with y_clean = y + K*n, new minus actual.  K 0.0195 and 0.03.

Candidates (definitions unchanged from their source READMEs; all inputs gate-legal, realised data end D-2,
DA of D-1 known at the D gate, solar = gate provider mean):
 a  chg_d M15  : 15 * clip((meanDA(D-1) - meanDA(D-2)) / sd60, +-1), flat over all 24 h   (research/e180_datrend)
 b  res14 c2 L56: 2 * trailing-14-row mean of residual-component shape (resid - day mean), rows ending D-2, on only when
                  its own trailing 56-row PnL proxy (sum_h res14*DV, ending D-2) > 0; hours 06-23   (research/mid180_mech)
 c  solar cs5 L56: 5 MW/GW * (solar_fc - day mean) * sign(mean of XS over 56 rows ending D-2), XS = sum_h SS*y;
                  hours 06-23  (research/mid180_size B; BUY_OFF already removed live)
 d  SOLAD10    : 10 MW/GW * SS * sign(trail28 XS ending D-2), all 24 h   (research/mid180_skeptic C2)
Selection data ended 04-29 (a), 04-13..04-17 (b, c), 05-01 (d): OOS = 2027-05-02..last settled day.
"""
import glob, json, os
import numpy as np, pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HERE = os.path.dirname(os.path.abspath(__file__))
CAP = 180.0
OOS0, R30 = '2027-05-02', '2026-11-23'

# ---------------- panel
rows = []
for f in sorted(glob.glob(os.path.join(ROOT, 'data', 'krejzac', 'days', '*.json'))):
    j = json.load(open(f))
    if not j.get('complete') or len(j.get('hours') or []) != 24:
        continue
    for x in j['hours']:
        c = x.get('spread_components_eur_mwh') or {}
        rows.append(dict(day=j['day'], h=x['hour_utc'], y=x['spread_eur_mwh'], da=x['day_ahead_price_eur_mwh'],
                         resid=c.get('residual'), net=x.get('our_net_mwh'), src='k'))
K_ = pd.DataFrame(rows)
v = []
for f in sorted(glob.glob(os.path.join(ROOT, 'data', 'opp180_dachg', 'r3_*.json'))):
    for x in json.load(open(f))['rows']:
        if x.get('market.spread_eur_mwh') is None:
            continue
        fund = sum(x[f'forecasts.{c}.implied_spread_eur_mwh'] for c in ('wind', 'solar', 'load', 'thermal'))
        v.append(dict(day=x['delivery_utc'][:10], h=x['hour_utc'], y=x['market.spread_eur_mwh'],
                      da=x['market.day_ahead_price_eur_mwh'], resid=x['market.spread_eur_mwh'] - fund,
                      net=x['team.net_energy_mwh'], sol=float(np.mean(x['forecasts.solar.forecasters_mw'])), src='v'))
V = pd.DataFrame(v)
V = V[V.groupby('day').y.transform('size') == 24]
# consistency check VM vs krejzac on overlapping r3 hours
m = K_.merge(V, on=['day', 'h'], suffixes=('_k', '_v'))
CHECK = dict(n=len(m), dy=float((m.y_k - m.y_v).abs().max()), dres=float((m.resid_k - m.resid_v).abs().max()),
             dnet=float((m.net_k - m.net_v).abs().max()))
P = pd.concat([K_[~K_.day.isin(V.day)], V], ignore_index=True)
A = pd.read_parquet(os.path.join(ROOT, 'data', 'lead180_reverse', 'allhours.parquet'))[['day', 'h', 'solar_fc']]
P = P.merge(A, on=['day', 'h'], how='left')
P['sol'] = P.sol.fillna(P.solar_fc)
piv = lambda c: P.pivot(index='day', columns='h', values=c).sort_index().reindex(columns=range(24))
Y, DA, RES, N, SOL = piv('y'), piv('da'), piv('resid'), piv('net'), piv('sol')
days = Y.index.values
assert (pd.to_datetime(days[1:]) - pd.to_datetime(days[:-1]) == pd.Timedelta(days=1)).all(), 'gap in panel'
N = N.fillna(0.0)
HR = np.arange(24)[None, :]
DAYH = (HR >= 6).astype(float)
DV = Y.sub(Y.mean(1), axis=0)

# ---------------- signals
dam = DA.mean(1)
chg = dam.shift(1) - dam.shift(2)
sd60 = chg.shift(1).rolling(60, min_periods=20).std()
fr = (chg / sd60).clip(-1, 1).fillna(0.0).values[:, None]
dq_a = 15.0 * fr * np.ones((1, 24))

RDV = RES.sub(RES.mean(1), axis=0)
res14 = RDV.shift(2).rolling(14, min_periods=7).mean().fillna(0.0)
g = pd.Series(np.nansum(res14.values * DV.values, 1), index=days).shift(2).rolling(56, min_periods=10).mean()
gate_b = (g > 0).astype(float).values[:, None]
dq_b = 2.0 * res14.values * gate_b * DAYH

SS = ((SOL - SOL.mean(1).values[:, None]) / 1000.0)
XS = pd.Series(np.where(SS.notna().all(1), np.nansum(SS.values * Y.values, 1), np.nan), index=days)
SS = SS.fillna(0.0).values
sgn = lambda L: np.sign(XS.shift(2).rolling(L, min_periods=5).mean()).fillna(0.0).values[:, None]
dq_c = 5.0 * SS * sgn(56) * DAYH
dq_d = 10.0 * SS * sgn(28)
dq_d_day = dq_d * DAYH

C = {'a chg_d M15': dq_a, 'b res14 c2 L56': dq_b, 'c solar cs5 L56': dq_c, 'd SOLAD10': dq_d,
     'd2 SOLAD10 06-23 only': dq_d_day, 'b+c': dq_b + dq_c, 'a+b+c': dq_a + dq_b + dq_c}


def inc(dq, K):
    n = N.values
    q1 = np.clip(n + dq, -CAP, CAP)
    yc = Y.values + K * n
    return pd.Series(np.nansum(q1 * (yc - K * q1) - n * (yc - K * n), 1), index=days)


def t(x):
    x = x.dropna(); return x.mean() / x.std(ddof=1) * np.sqrt(len(x)) if len(x) > 2 else np.nan


def st(x):
    x = x.dropna(); s = np.sort(x.values)
    return dict(n=len(x), mean=x.mean(), t=t(x), ex5=s[:-5].mean(), worst=s.min(), pos=(x > 0).mean())


# prior hist t (pre-r3 / no-crowd archive) as reported by the source READMEs (not redone here)
HIST_T = {'a chg_d M15': 1.5, 'b res14 c2 L56': -0.9, 'c solar cs5 L56': 0.45, 'd SOLAD10': 0.4, 'd2 SOLAD10 06-23 only': 0.4}
PRIOR_LIVE = {'a chg_d M15': '+1772 (2.1) r3 to 04-29', 'b res14 c2 L56': '+1669 (2.8) r3 to 04-04',
              'c solar cs5 L56': '+1930 (2.16) r3 to 04-15', 'd SOLAD10': '+4590 (2.4) r3 to 05-01'}

out = []
pr = lambda s: (print(s), out.append(s))
pr(f'panel {days[0]}..{days[-1]} ({len(days)} d); VM-vs-krejzac overlap {CHECK}')
pr(f'r3 days {int((days >= R30).sum())}, OOS {OOS0}..{days[-1]} {int((days >= OOS0).sum())} d')
res = {}
for K in (0.0195, 0.03):
    pr(f'\n=== K {K}: increment EUR/day over actual live net (t) ===')
    pr(f'{"cand":24s} {"r3 full":>16s} {"pre-OOS r3":>16s} {"OOS May-Jun":>16s} {"OOS ex5":>8s} {"OOS worst":>9s} '
       f'{"May":>7s} {"Jun":>7s} {"%+":>4s} {"t_hist":>6s} {"z":>5s} tier')
    for name, dq in C.items():
        x = inc(dq, K)
        r3 = x[days >= R30]; pre = x[(days >= R30) & (days < OOS0)]; oos = x[days >= OOS0]
        a, b, o = st(r3), st(pre), st(oos)
        mo = oos.groupby(oos.index.str[:7]).mean()
        th = HIST_T.get(name, np.nan)
        z = (th + a['t']) / np.sqrt(2)
        tierA = th >= 2 and a['mean'] >= 0 and a['ex5'] > 0
        tierB = np.sign(th) == np.sign(a['t']) and z >= 2
        tier = 'A' if tierA else 'B' if tierB else ('-' if np.isnan(th) else 'fail')
        res[(K, name)] = dict(r3=a, pre=b, oos=o, z=z, tier=tier, th=th)
        pr(f'{name:24s} {a["mean"]:+7.0f} ({a["t"]:+4.2f}) {b["mean"]:+7.0f} ({b["t"]:+4.2f}) {o["mean"]:+7.0f} ({o["t"]:+4.2f}) '
           f'{o["ex5"]:+8.0f} {o["worst"]:+9.0f} {mo.get("2027-05", np.nan):+7.0f} {mo.get("2027-06", np.nan):+7.0f} '
           f'{o["pos"]*100:4.0f} {th:+6.2f} {z:+5.2f} {tier}')
    # r3 months for each candidate
    pr('r3 months (EUR/day k):')
    for name, dq in C.items():
        x = inc(dq, K); r3 = x[days >= R30]
        mo = r3.groupby(r3.index.str[:7]).mean()
        pr(f'  {name:24s} ' + ' '.join(f'{k[2:]}:{v/1e3:+.1f}' for k, v in mo.items()))

# diagnostics on the OOS window
o = days >= OOS0
pr('\n--- OOS diagnostics ---')
pr(f'gate_b on share: r3 {gate_b[days >= R30].mean():.2f}, OOS {gate_b[o].mean():.2f}')
pr(f'solar sign L56 in OOS: {pd.Series(sgn(56)[o, 0]).value_counts().to_dict()}; L28: {pd.Series(sgn(28)[o, 0]).value_counts().to_dict()}')
mid = DV.values[:, 9:15].mean(1)
pr(f'09-14 shape mean (EUR/MWh): r3 pre-OOS {mid[(days >= R30) & ~o].mean():+.1f}, OOS {mid[o].mean():+.1f} '
   f'(May {mid[o & (pd.Index(days).str[:7] == "2027-05")].mean():+.1f}, Jun {mid[o & (pd.Index(days).str[:7] == "2027-06")].mean():+.1f})')
rmid = RDV.values[:, 9:15].mean(1)
pr(f'09-14 residual shape: r3 pre-OOS {rmid[(days >= R30) & ~o].mean():+.1f}, OOS {rmid[o].mean():+.1f}')
sig = pd.Series(fr[:, 0], index=days); dmy = Y.mean(1)
for lab, msk in (('r3 pre-OOS', (days >= R30) & ~o), ('OOS', o)):
    pr(f'corr(chg_d frac, day mean spread) {lab}: {np.corrcoef(sig[msk], dmy[msk])[0, 1]:+.3f} (n {msk.sum()})')
pr(f'OOS mean |net| actual {np.abs(N.values[o]).mean():.1f} MW; mean |dq| a {np.abs(dq_a[o]).mean():.1f} b {np.abs(dq_b[o]).mean():.1f} '
   f'c {np.abs(dq_c[o]).mean():.1f} d {np.abs(dq_d[o]).mean():.1f}')
open(os.path.join(HERE, 'out_evaluate.txt'), 'w').write('\n'.join(out) + '\n')

# pre-r3 cross-check on the same panel: r2 (2025-07-31..2026-11-22) over our actual 60 MW net, overlay MW unchanged,
# clip 180 (as e180 re-scored). Not a substitute for the source hist t (2023-24 archive), just a same-code check.
pr('\n--- r2 same-code check (K 0.0195): mean (t), months + ---')
r2m = (days >= '2025-07-31') & (days < R30)
for name, dq in C.items():
    x = inc(dq, 0.0195)[r2m]; mo = x.groupby(x.index.str[:7]).mean()
    pr(f'  {name:24s} {x.mean():+6.0f} ({t(x):+4.2f})  {(mo > 0).sum()}/{len(mo)}')
open(os.path.join(HERE, 'out_evaluate.txt'), 'w').write('\n'.join(out) + '\n')
