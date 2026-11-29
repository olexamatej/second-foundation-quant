"""Checks for bot/solar_bias.py + bot.strategy._with_solar_bias (run: .venv/bin/python -m research.summer28_solar.test_solar_bias LIVE_PARQUET)."""
import sys, tempfile, types
from pathlib import Path
import numpy as np, pandas as pd
from bot import solar_bias as sb
from bot import strategy as st
from bot import strategy_rhat_mm as mm
from bot.features import PROVIDERS, DA_WEIGHTS

L = pd.read_parquet(sys.argv[1]).sort_values('t')
L = L[(L.t >= '2027-03-20') & (L.t < '2027-10-01')].copy()
L['day'] = L.t.dt.strftime('%Y-%m-%d'); L['h'] = L.t.dt.hour
L['dav'] = L[[f'solar_p{i}' for i in range(1, 5)]].to_numpy(float) @ np.asarray(DA_WEIGHTS['solar']) / 1e3
L['sr'] = L.solar_act / 1e3
# research reference (s_c2_reclear.c2legs, C2_12)
m = L[L.h.between(8, 15)]
dm = m.groupby('day').agg(se=('sr', 'mean'), sdm=('dav', 'mean'), sdx=('dav', 'max')); dm['se'] = dm.se - dm.sdm
dm = dm.reindex(pd.date_range(dm.index.min(), dm.index.max()).strftime('%Y-%m-%d')); dm['b3'] = dm.se.rolling(3).mean().shift(2)
b3 = L.day.map(dm.b3).values; sdx = L.day.map(dm.sdx).values
w = np.where(L.dav.values >= 0.3, L.dav.values / np.clip(sdx, 0.3, None), 0.0)
L['ref'] = np.clip(-12 * np.nan_to_num(b3 * w), -60, 60)
L.loc[~L.t.dt.month.isin(list(sb.MONTHS)), 'ref'] = 0.0

sb.HIST_LOG = Path(tempfile.mkdtemp()) / 'h.json'; sb.DB = Path('/nonexistent')
def rows(g, real):
    out = []
    for t, r in zip(g.t, g.itertuples()):
        o = {'delivery_start': t.isoformat(), 'delivery_utc': t.isoformat(), **{f'solar_{p}': float(getattr(r, f'solar_p{i+1}')) for i, p in enumerate(PROVIDERS)}}
        out.append(o)
    return out
days = sorted(L.day.unique()); got = {}
# fake __main__.merge_live and tap
fake = types.ModuleType('fakemain'); calls = []
fake.merge_live = lambda spreads, data: calls.append(1) or spreads
sys.modules['__main__'] = fake; sb.tap(); sb.tap()
assert getattr(fake.merge_live, '_solar_bias_tap', False), 'tap not installed'
for i, day in enumerate(days):
    # round data for D: latest published = D-2 plus two predecessors (realised complete)
    rel = days[max(0, i - 4):max(0, i - 1)]
    g = L[L.day.isin(rel)]
    data = {'outlook': rows(g, False),
            'realised_fundamentals': [{'delivery_start': t.isoformat(), 'solar_mw': float(s), 'realised_available': True} for t, s in zip(g.t, g.solar_act)]}
    fake.merge_live(None, data)
    gd = L[L.day == day]
    brief = {'delivery_day': day, 'outlook': rows(gd, False), 'products': [t.isoformat() for t in gd.t],
             'order_constraints': {'max_buy_mw_per_product': 180.0, 'max_sell_mw_per_product': 180.0}}
    lg = sb.legs(brief, 12.0)
    for t in gd.t: got[t] = lg.get(t.isoformat(), 0.0)
import json; hk = sorted(json.loads(sb.HIST_LOG.read_text())); print("hist", len(hk), hk[:3], hk[-3:])
assert len(calls) == len(days), 'tap must call through exactly once per round'
L['got'] = L.t.map(got)
mm_ = L.t >= '2027-04-05'
ref = L.ref.where(L.ref.abs() >= 1.0, 0.0)
d = (L.got - ref)[mm_]
print(f'parity: hours {mm_.sum()} nonzero ref {(ref[mm_] != 0).sum()} got {(L.got[mm_] != 0).sum()} max|diff| {d.abs().max():.6f} MW sd(ref) {ref[mm_].std():.2f}')
assert d.abs().max() < 1e-6

# netting checks on real convex ladders
rng = np.random.default_rng(0)
def N(orders, p):
    return sum(o['volume_mw'] for o in orders if o['side'] == 'buy' and o['price_eur_mwh'] >= p) - \
           sum(o['volume_mw'] for o in orders if o['side'] == 'sell' and o['price_eur_mwh'] <= p)
lim = {'price_floor_eur_mwh': -500.0, 'price_cap_eur_mwh': 4000.0, 'max_orders_per_side_per_product': 10,
       'max_buy_mw_per_product': 180.0, 'max_sell_mw_per_product': 180.0}
worst_exact = worst_c = 0.0
for trial in range(300):
    rh = rng.uniform(-50, 250); leg = rng.choice([-1, 1]) * rng.uniform(1, 60)
    book = [{'delivery_utc': 'P', 'side': s, 'price_eur_mwh': p, 'volume_mw': v} for s, p, v in mm.convex_mm_ladder(rh, 180, 180, 10, -500, 4000)]
    orig = sb.legs
    sb.legs = lambda brief, gain: {'P': leg}
    try:
        lim10 = dict(lim); out10 = st._with_solar_bias({'order_constraints': lim10}, book)
        limbig = dict(lim, max_orders_per_side_per_product=1000); outbig = st._with_solar_bias({'order_constraints': limbig}, book)
    finally:
        sb.legs = orig
    for out, nmax in ((out10, 10), (outbig, 1000)):
        b = [o for o in out if o['side'] == 'buy']; s = [o for o in out if o['side'] == 'sell']
        assert len(b) <= nmax and len(s) <= nmax
        assert sum(o['volume_mw'] for o in b) <= 180 + 1e-6 and sum(o['volume_mw'] for o in s) <= 180 + 1e-6
        if b and s: assert max(o['price_eur_mwh'] for o in b) < min(o['price_eur_mwh'] for o in s), 'crossing'
    px = np.array([o['price_eur_mwh'] for o in book + outbig])
    for p in rng.uniform(rh - 80, rh + 80, 400):
        if np.min(np.abs(px - p)) < 0.011:  # the deliberate one-cent gap between a flipped tranche and its origin
            continue
        want = np.clip(N(book, p) + leg, -180, 180)
        worst_exact = max(worst_exact, abs(N(outbig, p) - want))
    # compressed: net at the original ladder's mid-tranche prices may move by merging; report the mean abs error
    worst_c = max(worst_c, np.mean([abs(N(out10, p) - np.clip(N(book, p) + leg, -180, 180)) for p in rng.uniform(rh - 60, rh + 60, 200)]))
print(f'netting: max |N_out - clip(N_book+leg)| uncompressed {worst_exact:.4f} MW; worst mean abs err with 10/side {worst_c:.2f} MW')
assert worst_exact < 0.15  # 0.001 MW flooring and the 0.1 MW minimum tranche
# gain 0 -> book unchanged
st.SOLAR_BIAS_GAIN = 0.0; assert st._with_solar_bias({'order_constraints': lim}, book) is book; st.SOLAR_BIAS_GAIN = 12.0
print('NAME', st.NAME[-60:])
print('ALL OK')
