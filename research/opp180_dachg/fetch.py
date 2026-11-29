"""GET-only cache of VM rounds/r3/analysis, one request per month (the full window gives 'disk I/O error').
Writes data/opp180_dachg/r3_<YYYY-MM>.json. Re-fetches the last month every run.
  .venv/bin/python -I research/opp180_dachg/fetch.py
"""
import json, os, time, urllib.request
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, 'data', 'opp180_dachg'); os.makedirs(OUT, exist_ok=True)
BASE = 'http://10.77.42.1/dashboard/api/agent/v1/rounds/r3/analysis'
F = ','.join(['delivery_utc', 'hour_utc', 'market.spread_eur_mwh', 'market.day_ahead_price_eur_mwh',
              'forecasts.wind.forecasters_mw', 'forecasts.solar.forecasters_mw',
              'forecasts.wind.implied_spread_eur_mwh', 'forecasts.solar.implied_spread_eur_mwh',
              'forecasts.load.implied_spread_eur_mwh', 'forecasts.thermal.implied_spread_eur_mwh',
              'team.net_energy_mwh', 'strategy'])
CH = [('2026-11-23', '2026-11-30'), ('2026-12-01', '2026-12-31'), ('2027-01-01', '2027-01-31'), ('2027-02-01', '2027-02-28'),
      ('2027-03-01', '2027-03-31'), ('2027-04-01', '2027-04-30'), ('2027-05-01', '2027-05-31'), ('2027-06-01', '2027-06-30')]
for i, (a, b) in enumerate(CH):
    p = os.path.join(OUT, f'r3_{a[:7]}.json')
    if os.path.exists(p) and i < len(CH) - 1:
        continue
    url = f'{BASE}?start={a}&end={b}&fields={F}'
    for k in range(4):
        try:
            j = json.load(urllib.request.urlopen(url, timeout=180)); break
        except Exception as e:
            print(a, 'retry', type(e).__name__, e); time.sleep(5 * (k + 1)); j = None
    if j is None:
        raise SystemExit(f'failed {a}')
    json.dump(j, open(p, 'w')); print(a, b, len(j.get('rows', [])))
    time.sleep(1)
