"""Exact template match: does a team's day PnL equal sum_b q_b * blocksum_b with q_b on a cap grid?
PnL is exactly linear in the common hourly spreads (full-buy team matches the full_buy benchmark to 1e-9)."""
import sys, os, itertools, numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
from load import load
BLOCKS = {'night': range(0, 6), 'morning': range(6, 10), 'solar': range(10, 16), 'evening': range(16, 21), 'late': range(21, 24)}
def run(teams, tol=1.0, levels=(-1, -.5, 0, .5, 1)):
    S, T, M = load()
    combos = np.array(list(itertools.product(levels, repeat=len(BLOCKS))))  # (C,5)
    out = []
    for day, row in M.iterrows():
        cap = row.cap
        s = S.loc[day].values
        B = np.array([s[list(h)].sum() for h in BLOCKS.values()])
        vals = cap * combos @ B
        sub = T[(T.day == day) & T.team.isin(teams)]
        for _, t in sub.iterrows():
            hit = np.where(np.abs(vals - t.pnl) < tol)[0]
            # constant MW implied
            fb = s.sum(); qc = t.pnl / fb if abs(fb) > 1e-9 else np.nan
            out.append(dict(day=day, cap=cap, team=t.team, pnl=t.pnl, n_hit=len(hit),
                            tmpl=tuple(combos[hit[0]]) if len(hit) else None, qconst=qc))
    return pd.DataFrame(out)
if __name__ == '__main__':
    L = ['Shift Happens', 'Mixstars', 'Meow', 'Pastikari', 'qs595', 'bahnaci.cz', 'Els Quantre Fantàstics',
         'fritezovane opice', 'Gaians', 'nahé op(i)ce']
    D = run(L)
    D.to_csv(os.path.join(os.path.dirname(__file__), 'out_templates.csv'), index=False)
    D['matched'] = D.n_hit > 0
    D['zero'] = D.pnl.abs() < 1
    print(D.groupby(['cap', 'team'])[['matched', 'zero']].mean().round(2).unstack(0))
    m = D[D.matched & ~D.zero]
    print(m.groupby(['cap', 'team']).tmpl.agg(lambda x: x.value_counts().head(4).to_dict()).to_string())
