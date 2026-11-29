"""Load krejzac day files into tidy arrays: spreads S[d,24], team PnL P[d,team], meta."""
import json, os, numpy as np, pandas as pd
ROOT = os.path.join(os.path.dirname(__file__), '..', '..', 'data', 'krejzac', 'days')
def load():
    rows, S, meta = [], {}, []
    for f in sorted(os.listdir(ROOT)):
        d = json.load(open(os.path.join(ROOT, f)))
        if not d.get('complete') or not d.get('hours') or len(d['hours']) != 24:
            continue
        day = d['day']
        sp = [h['spread_eur_mwh'] for h in sorted(d['hours'], key=lambda h: h['hour_utc'])]
        if any(x is None for x in sp):
            continue
        S[day] = sp
        meta.append(dict(day=day, cap=d.get('cap_mw'), regime=d.get('regime'), winner=d.get('winner_proxy')))
        for t in d['teams']:
            rows.append(dict(day=day, team=t['team_name'], pnl=t['pnl_eur'], style=t.get('inferred_style'),
                             bench=t.get('matches_benchmark'), mw=t.get('implied_avg_mw'), rank=t.get('day_rank')))
    S = pd.DataFrame(S).T.sort_index(); S.columns = range(24)
    return S, pd.DataFrame(rows), pd.DataFrame(meta).set_index('day')
