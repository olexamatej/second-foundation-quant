"""sf_r7_ps: leaders' stance around the 20->60 MW switch (2025-07-31). Read-only, local data only."""
import json, glob, numpy as np, pandas as pd
D = json.load(open('/tmp/sfm/teams.json'))
TOP = ['aLLMighty aLLMonds', 'gex', 'Els Quantre Fantàstics', 'fritezovane opice', '2Good2BeTrue']
US = 'bahnaci.cz'
id2n = {t['team_id']: t['team_name'] for t in D['teams']}
rows = []
for x in D['daily']:
    p = dict(x['published_pnl_eur']) if isinstance(x['published_pnl_eur'], list) else x['published_pnl_eur']
    r = {'day': x['day'], 'cap': x['cap_mw'], 'fb': x['full_buy_eur'], 'hb': x['hourly_bias_eur']}
    for k, v in p.items():
        if id2n.get(k) in TOP + [US]: r[id2n[k]] = v
    rows.append(r)
P = pd.DataFrame(rows).set_index('day').sort_index()
# hourly spreads
S = []
for f in sorted(glob.glob('/tmp/sfm/r_*.json')):
    for d in json.load(open(f))['days']:
        for r in d['rows']:
            S.append((r['delivery_utc'], r['day_ahead_price_eur_mwh'], r['spread_eur_mwh']))
S = pd.DataFrame(S, columns=['t', 'da', 's']).drop_duplicates('t'); S['t'] = pd.to_datetime(S.t, utc=True); S = S.set_index('t').sort_index()
S['day'] = S.index.strftime('%Y-%m-%d'); S['h'] = S.index.hour
P.to_parquet('out_P.parquet') if False else None
names = TOP + [US]
short = {n: n.split()[0][:9] for n in names}
# ---- 1. window PnL and share of lead
win = P.loc['2025-07-24':'2025-08-31']
pre = P.loc[:'2025-07-30']; post = P.loc['2025-07-31':]
print('=== 1a. PnL k€ by block (lead = team - us)')
blocks = {'20MW all 01-01..07-23': P.loc[:'2025-07-23'], 'pre-wk 07-24..07-30': P.loc['2025-07-24':'2025-07-30'],
          'wk1 07-31..08-06': P.loc['2025-07-31':'2025-08-06'], 'wk2 08-07..08-13': P.loc['2025-08-07':'2025-08-13'],
          'wk3-4 08-14..08-31': P.loc['2025-08-14':'2025-08-31'], '60MW rest 09-01..10-29': P.loc['2025-09-01':]}
tab = pd.DataFrame({b: (v[names].sum() / 1e3) for b, v in blocks.items()}).T
tab['full_buy@cap'] = [v.fb.sum() / 1e3 for v in blocks.values()]
tab['days'] = [len(v) for v in blocks.values()]
print(tab.round(1).rename(columns=short).to_string())
lead = P[TOP].sub(P[US], axis=0)
tot = lead.sum(); w = lead.loc['2025-07-31':'2025-08-31'].sum(); w1 = lead.loc['2025-07-31':'2025-08-06'].sum()
print('\n=== 1b. lead over us k€: total (01-01..10-29), first-month 07-31..08-31, first week, share')
print(pd.DataFrame({'total': tot / 1e3, 'm1': w / 1e3, 'wk1': w1 / 1e3, 'm1_share': w / tot, 'post60_total': lead.loc['2025-07-31':].sum() / 1e3}).round(2).rename(index=short).to_string())
# ---- stance: weekly regression pnl = a + beta*fb + g*hb  (beta = net long fraction of cap, day-level)
print('\n=== 1c. stance proxy: beta of daily PnL on full_buy@cap (≈ avg net long share of cap); weekly blocks; t in ()')
def beta(y, X):
    Xm = np.column_stack([np.ones(len(y)), X]); b, *_ = np.linalg.lstsq(Xm, y, rcond=None); r = y - Xm @ b
    se = np.sqrt(np.diag(np.linalg.inv(Xm.T @ Xm)) * r.var(ddof=Xm.shape[1])); return b[1], b[1] / se[1]
wk = [('06-26..07-09', '2025-06-26', '2025-07-09'), ('07-10..07-23', '2025-07-10', '2025-07-23'), ('07-24..07-30', '2025-07-24', '2025-07-30'),
      ('07-31..08-06', '2025-07-31', '2025-08-06'), ('08-07..08-13', '2025-08-07', '2025-08-13'), ('08-14..08-20', '2025-08-14', '2025-08-20'),
      ('08-21..08-31', '2025-08-21', '2025-08-31'), ('09-01..09-30', '2025-09-01', '2025-09-30'), ('10-01..10-29', '2025-10-01', '2025-10-29')]
out = {}
for lab, a, b in wk:
    s = P.loc[a:b]; out[lab] = {short[n]: f"{beta(s[n].values, s.fb.values)[0]:+.2f}({beta(s[n].values, s.fb.values)[1]:+.1f})" for n in names}
    out[lab]['fb k€/d'] = f"{s.fb.mean()/1e3:+.1f}"
print(pd.DataFrame(out).T.to_string())
P.to_csv('out_daily.csv')
S.to_parquet('/tmp/sfm_ps_S.parquet')
