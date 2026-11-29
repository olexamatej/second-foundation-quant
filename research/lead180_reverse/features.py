"""Hourly gate-known features for r3 from the VM analysis dump (/tmp/r3.json, cached copy in data/lead180_reverse/)
plus our logged gate S_hat and our actual signed filled MW per hour."""
import json, os, shutil, numpy as np, pandas as pd
HERE = os.path.dirname(__file__)
REPO = os.path.join(HERE, '..', '..')
CACHE = os.path.join(REPO, 'data', 'lead180_reverse', 'r3_analysis.json')
def _r3():
    if not os.path.exists(CACHE):
        os.makedirs(os.path.dirname(CACHE), exist_ok=True); shutil.copy('/tmp/r3.json', CACHE)
    return json.load(open(CACHE))['rows']
def hourly():
    out = []
    for r in _r3():
        f = r['forecasts']; day = r['delivery_utc'][:10]
        rec = dict(day=day, h=r['hour_utc'], spread=r['market']['spread_eur_mwh'],
                   nowcast=r['diagnostic_nowcast']['spread_eur_mwh'])
        for k in ('wind', 'solar', 'load'):
            fm = np.mean(f[k]['forecasters_mw']); rec[k + '_fc'] = fm
            rec[k + '_dev'] = (fm - f[k]['da_view_mw']) * f[k]['spread_per_mw_eur']  # EUR/MWh implied by provider-mean vs DA view
        rec['thermal_ann'] = f['thermal']['announced_mw']
        out.append(rec)
    H = pd.DataFrame(out)
    # our gate S_hat (last record per day)
    sh = {}
    for l in open(os.path.join(REPO, 'runs', 'live', 'shat_final.jsonl')):
        d = json.loads(l); sh[d['day']] = d['s_hat']
    H['shat'] = [sh.get(d, [np.nan] * 24)[h] if d in sh else np.nan for d, h in zip(H.day, H.h)]
    # our actual signed filled MW
    q = {}
    for l in open(os.path.join(REPO, 'runs', 'live', 'pnl.jsonl')):
        d = json.loads(l)
        if d.get('voided_by'): continue
        acc = {}
        for x in d['hours']:
            acc[int(x['hour'])] = acc.get(int(x['hour']), 0) + (1 if x['side'] == 'buy' else -1) * x['filled']
        q[d['day']] = acc
    H['our_q'] = [q[d].get(h, 0.0) if d in q else np.nan for d, h in zip(H.day, H.h)]
    return H
