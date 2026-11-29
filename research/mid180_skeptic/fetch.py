"""Cache VM rounds/r3/analysis (GET only, sequential, month chunks) under data/mid180_skeptic/."""
import json, os, time, urllib.request
OUT = os.path.join(os.path.dirname(__file__), '..', '..', 'data', 'mid180_skeptic')
BASE = 'http://10.77.42.1/dashboard/api/agent/v1/rounds/r3/analysis'
F = 'delivery_utc,hour_utc,market.spread_eur_mwh,market.day_ahead_price_eur_mwh,forecasts.wind.forecasters_mw,forecasts.solar.forecasters_mw,forecasts.load.forecasters_mw,team.net_energy_mwh'
CH = [('2026-11-23', '2026-12-31'), ('2027-01-01', '2027-01-31'), ('2027-02-01', '2027-02-28'), ('2027-03-01', '2027-03-31'), ('2027-04-01', '2027-04-30'), ('2027-05-01', None)]
for a, b in CH:
    p = os.path.join(OUT, f'r3_{a}.json')
    if os.path.exists(p) and b: continue
    url = f'{BASE}?start={a}' + (f'&end={b}' if b else '') + f'&fields={F}'
    j = None
    for k in range(3):
        try:
            j = json.load(urllib.request.urlopen(url, timeout=120)); break
        except Exception as e:
            print(a, 'retry', e); time.sleep(5)
    if j is None: continue
    json.dump(j, open(p, 'w')); print(a, b, len(j.get('rows', [])))
    time.sleep(1)
