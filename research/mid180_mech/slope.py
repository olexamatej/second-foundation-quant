"""(b) Supply/demand steepness by hour from released DA curves (data/sf_shadow/curves 2026-05..2027-02-14,
data/orders_decode/curves 2025-05..2026-12-02). For each product: clearing price, and the price move when demand
shifts by +/-90 MW (a buy or sell block of 90 MW at market) -> EUR/MWh per MW (half-up + half-down average).
Prints median slope by hour for r2 (60 MW) vs r3 (180 MW), and by month for midday vs shoulder hours."""
import glob, json, os, sys
import numpy as np, pandas as pd
REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, REPO)
from bot.impact import clear  # read-only import

DQ = 90.0


def px(price, sup, dem, shift):
    return clear(price, sup, dem + shift)[0]


rows = {}
files = sorted(glob.glob(os.path.join(REPO, 'data/orders_decode/curves/*.json'))) + sorted(glob.glob(os.path.join(REPO, 'data/sf_shadow/curves/*.json')))
for f in files:
    c = json.load(open(f))
    for p in c.get('products') or []:
        t = pd.Timestamp(p['delivery_start'])
        pr = np.asarray(p['price_eur_mwh'], float); s = np.asarray(p['cumulative_supply_mw'], float); d = np.asarray(p['cumulative_demand_mw'], float)
        p0 = px(pr, s, d, 0); pu = px(pr, s, d, DQ); pdn = px(pr, s, d, -DQ)
        rows[(t.strftime('%Y-%m-%d'), t.hour)] = dict(p0=p0, up=(pu - p0) / DQ, dn=(p0 - pdn) / DQ)
S = pd.DataFrame(rows).T.reset_index(); S.columns = ['day', 'h', 'p0', 'up', 'dn']
S = S.astype({'p0': float, 'up': float, 'dn': float})
S['slope'] = (S.up + S.dn) / 2
S['rnd'] = np.where(S.day >= '2026-11-23', 'r3', 'r2')
S['wint'] = S.day.str[5:7].isin(['11', '12', '01', '02'])
S.to_parquet(os.path.join(REPO, 'data/mid180_mech/slopes.parquet'))
pd.set_option('display.width', 250)
print('days per round', S.groupby('rnd').day.nunique().to_dict(), S.day.min(), S.day.max())
print('\nmedian slope EUR/MWh per MW (avg of +/-90 MW demand shift), by hour')
g = S.groupby(['rnd', 'h']).slope.median().unstack(0)
g['r2_winter'] = S[(S.rnd == 'r2') & S.wint].groupby('h').slope.median()
g['r3/r2w'] = g.r3 / g.r2_winter
print(g.loc[[0, 3, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 18, 20, 22]].round(4).T.to_string())
print('\nmean slope (trimmed: clip 0..0.5) midday 10-13 vs 06-08/16-19, by month')
S['sc'] = S.slope.clip(0, 0.5)
S['blk'] = np.where(S.h.between(10, 13), 'mid', np.where(S.h.isin([6, 7, 8, 16, 17, 18, 19]), 'shoulder', 'other'))
m = S[S.blk != 'other'].groupby([S.day.str[:7], 'blk']).sc.median().unstack()
m['ratio'] = m['mid'] / m['shoulder']
print(m.round(4).T.to_string())
