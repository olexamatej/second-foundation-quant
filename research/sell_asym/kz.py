import json,glob,pandas as pd
rows=[];hrs=[]
for f in sorted(glob.glob('data/krejzac/days/*.json')):
    d=json.load(open(f))
    if not d.get('complete'): continue
    els=[t for t in d['teams'] if t['team_name'].lower().startswith('els')]
    rows.append(dict(day=d['day'],regime=d['regime'],cap=d['cap_mw'],us=d['our_team']['pnl_eur'],net=d['our_team']['net_mwh'],
        ms=d['benchmarks']['mean_spread_eur_mwh'],pos=d['benchmarks']['positive_spread_hours'],neg=d['benchmarks']['negative_spread_hours']))
    for h in d['hours']:
        hrs.append(dict(day=d['day'],h=h['hour_utc'],y=h['spread_eur_mwh'],q=h['our_net_mwh'],pnl=h['our_pnl_eur'],da=h['day_ahead_price_eur_mwh']))
D=pd.DataFrame(rows);H=pd.DataFrame(hrs)
D.to_parquet('/tmp/sf_asym/kz_days.parquet');H.to_parquet('/tmp/sf_asym/kz_hours.parquet')
print(D.regime.value_counts());print(D.groupby('regime')[['pos','neg','ms']].agg(['min','max']))
print(D.day.min(),D.day.max(),len(D))
