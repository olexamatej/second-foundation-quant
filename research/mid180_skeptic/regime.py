"""(3) Regime-change risk.
A. Midday shape (mean spread-daymean 09-14) by r3 month and half-month, rolling 28 d, linear trend over r3 days.
B. Effective MW by block, per team and for the field (sum of the 20 other teams), from the exact linear identity
   PnL_d = sum_h q_dh s_dh:  OLS of day PnL on block sums of spreads (00-05, 06-08, 09-14, 15-23), by r3 month.
   coef = average effective MW held in that block (position x spread covariance included). Tilt = mid - mean(other day blocks)."""
import sys, os, json, glob, numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import S, DV, PER, days, tstat
REPO = os.path.join(os.path.dirname(__file__), '..', '..')
M = DV.iloc[:, 9:15].mean(axis=1); r3 = M[PER == 'r3']
print('A. 09-14 shape (EUR/MWh, t) by r3 month / half:')
for mo, v in r3.groupby(r3.index.str[:7]):
    h = len(v) // 2
    print(f'  {mo} n={len(v):2d} {v.mean():+6.1f} (t {tstat(v):+.2f})  1st half {v.iloc[:h].mean():+6.1f} 2nd half {v.iloc[h:].mean():+6.1f}')
for a, b in (('2026-11-23', '2027-01-15'), ('2027-01-15', '2027-03-01'), ('2027-03-01', '2028')):
    v = r3[(r3.index >= a) & (r3.index < b)]; print(f'  {a}..{b}: n={len(v)} {v.mean():+.1f} (t {tstat(v):+.2f})')
x = np.arange(len(r3)); bcoef = np.polyfit(x, r3.values, 1)
res = r3.values - np.polyval(bcoef, x); se = np.sqrt(res.var(ddof=2) / ((x - x.mean()) ** 2).sum())
print(f'  linear trend over r3: {bcoef[0]*30:+.2f} EUR/MWh per 30 days (t {bcoef[0]/se:+.2f}); fitted start {np.polyval(bcoef,0):+.1f}, now {np.polyval(bcoef,len(r3)-1):+.1f}')
print('  last 28 / 14 days:', round(r3.iloc[-28:].mean(), 1), f'(t {tstat(r3.iloc[-28:]):+.2f})', round(r3.iloc[-14:].mean(), 1), f'(t {tstat(r3.iloc[-14:]):+.2f})')
print('  solar-normalised (mid shape per GW of 09-14 solar shape forecast):')
from common import SOL
ss = (SOL.iloc[:, 9:15].mean(axis=1) - SOL.mean(axis=1)) / 1000
for mo in sorted(set(r3.index.str[:7])):
    k = r3.index[r3.index.str[:7] == mo]; print(f'    {mo} solar shape {ss[k].mean():.2f} GW  mid/GW {r3[k].mean()/ss[k].mean():+.1f}')
# B
rows = []
for f in sorted(glob.glob(os.path.join(REPO, 'data', 'krejzac', 'days', '*.json'))):
    j = json.load(open(f))
    if j['day'] not in S.index: continue
    for t in j['teams']: rows.append((j['day'], t['team_name'], t['pnl_eur']))
P = pd.DataFrame(rows, columns=['day', 'team', 'pnl']).pivot(index='day', columns='team', values='pnl')
P['FIELD-ex-us'] = P.drop(columns=['bahnaci.cz']).sum(axis=1)
BL = {'night': range(0, 6), 'morn': range(6, 9), 'mid': range(9, 15), 'eve': range(15, 24)}
X = pd.DataFrame({k: S[list(v)].sum(axis=1) for k, v in BL.items()})
def expo(team, idx):
    y = P.loc[idx, team].dropna(); Z = X.loc[y.index].values
    b, *_ = np.linalg.lstsq(Z, y.values, rcond=None); e = y.values - Z @ b
    cov = np.linalg.inv(Z.T @ Z) * e.var(ddof=4); return b, np.sqrt(np.diag(cov))
TEAMS = ['Shift Happens', 'Meow', 'Mixstars', 'Pastikari', 'Els Quantre Fantàstics', 'Gaians', 'fritezovane opice', 'nahé op(i)ce', 'bahnaci.cz', 'FIELD-ex-us']
PERIODS = [('r2 H1', '2025-07-31', '2026-03-31'), ('r2 H2', '2026-04-01', '2026-11-23'), ('r3 Nov-Dec', '2026-11-23', '2027-01-01'),
           ('r3 Jan', '2027-01-01', '2027-02-01'), ('r3 Feb', '2027-02-01', '2027-03-01'), ('r3 Mar', '2027-03-01', '2027-04-01'), ('r3 Apr', '2027-04-01', '2028')]
print('\nB. effective MW: mid (09-14) coef and midday tilt = mid - mean(morn, eve), [t of mid coef]')
print(f'{"team":24s}' + ''.join(f'{p:>22s}' for p, _, _ in PERIODS))
out = {}
for t in TEAMS:
    line = f'{t[:24]:24s}'
    for p, a, b in PERIODS:
        idx = [d for d in P.index if a <= d < b]
        if len(idx) < 10 or P.loc[idx, t].isna().mean() > .5: line += f'{"-":>22s}'; continue
        bb, se = expo(t, idx); tilt = bb[2] - (bb[1] + bb[3]) / 2; out[(t, p)] = (bb[2], tilt)
        line += f'  {bb[2]:+6.0f} {tilt:+6.0f} [{bb[2]/se[2]:+5.1f}]'
    print(line)
pd.DataFrame([(t, p, m, tl) for (t, p), (m, tl) in out.items()], columns=['team', 'period', 'mid_mw', 'tilt_mw']).to_csv(
    os.path.join(os.path.dirname(__file__), 'out_regime_expo.csv'), index=False)
