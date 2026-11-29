"""Live proxy (sf60_level/refit style): q = sgn·min(60,|Ŝ|/0.039), pnl = q·spread − 0.02q², hourly, on logged live Ŝ."""
import json, glob, numpy as np, pandas as pd
P = pd.read_parquet('research/sf60_a4/panel_live.parquet')
lg = pd.DataFrame([json.loads(l) for l in open('/tmp/sfa4_shat.jsonl')]); lg['t'] = pd.to_datetime(lg.delivery_utc, utc=True)
S = lg.drop_duplicates('t', keep='last').set_index('t').s_hat
sp = {}
for f in glob.glob('/tmp/sfrefit/rd_*.json'):
    for r in json.load(open(f))['market']:
        if r['realised_available']: sp[pd.Timestamp(r['delivery_start']).tz_convert('UTC')] = r['spread_eur_mwh']
sp = pd.Series(sp).sort_index(); ix = S.index.intersection(sp.index); S, sp = S[ix], sp[ix]
mid = (ix.hour >= 8) & (ix.hour <= 14); day = ix.floor('D')
def pnl(s):
    q = np.sign(s) * np.minimum(60, np.abs(s) / 0.039); return (q * sp - 0.02 * q * q).groupby(day).sum()
B = pnl(S)
for c in ('morn_err1', 'short7'):
    x = P[c].reindex(day).fillna(0).to_numpy()
    for k in (15, 30, 60):
        d = pnl(S + k * x * mid) - B
        for lab, sel in (('all', d.index == d.index), ('<Jul', d.index < pd.Timestamp('2025-07-01', tz='UTC')), ('Jul+', d.index >= pd.Timestamp('2025-07-01', tz='UTC'))):
            e = d[sel]; print(f'{c:9s} k{k:3d} {lab:4s} n{len(e):4d} Δ {e.sum()/1e3:+7.1f}k t {e.mean()/(e.std()/np.sqrt(len(e))):+.2f} ex5 {e.sort_values().iloc[:-5].sum()/1e3:+.1f}k')
print('base live proxy k', round(B.sum()/1e3), 'days', len(B), B.index.min().date(), B.index.max().date())
