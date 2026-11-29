"""Build team-day and market-hour tables from the krejzac mirror (read-only)."""
import json, glob, os
import pandas as pd
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, 'data', 'lead180_trend')
os.makedirs(OUT, exist_ok=True)
T, H, D = [], [], []
for f in sorted(glob.glob(os.path.join(ROOT, 'data/krejzac/days/*.json'))):
    d = json.load(open(f))
    if not d.get('complete'):
        continue
    day = d['day']; cap = d.get('cap_mw')
    b = d['benchmarks']
    D.append(dict(day=day, cap=cap, regime=d.get('regime'), winner=d.get('winner_proxy'),
                  full_buy=b['full_buy_eur'], oracle=b['oracle_eur'], hourly_bias=b['hourly_bias_eur'],
                  mean_spread=b['mean_spread_eur_mwh'], our=d['our_team']['pnl_eur'] if d.get('our_team') else None,
                  our_net=d['our_team'].get('net_mwh') if d.get('our_team') else None))
    for t in d['teams']:
        T.append(dict(day=day, cap=cap, team=t['team_name'], pnl=t['pnl_eur'], rank=t.get('day_rank'),
                      style=t.get('inferred_style'), bench=t.get('matches_benchmark'), mw=t.get('implied_avg_mw')))
    for h in d['hours']:
        c = h.get('spread_components_eur_mwh') or {}
        H.append(dict(day=day, cap=cap, hour=h['hour_utc'], da=h['day_ahead_price_eur_mwh'],
                      rt=h['realised_price_eur_mwh'], spread=h['spread_eur_mwh'], driver=h.get('dominant_driver'),
                      our_net=h.get('our_net_mwh'), our_pnl=h.get('our_pnl_eur'),
                      **{'c_'+k: v for k, v in c.items()}))
pd.DataFrame(T).to_parquet(os.path.join(OUT, 'teams.parquet'))
pd.DataFrame(H).to_parquet(os.path.join(OUT, 'hours.parquet'))
pd.DataFrame(D).to_parquet(os.path.join(OUT, 'days.parquet'))
print(len(T), len(H), len(D))
