"""H5 subsets: same EW-ridge RLS, restricted coefficient sets (intercepts only / Ŝ slopes only / fundamentals only)."""
import itertools, numpy as np, pandas as pd, tvc
SUB = {'icpt': slice(0, 5), 'slope': slice(5, 10), 'fund': slice(10, 13), 'icpt+slope': slice(0, 10)}
X0 = tvc.X; P = tvc.P; rows = []
for nm, sl in SUB.items():
    tvc.X = lambda P, sl=sl: X0(P)[:, sl]
    for hl, al in itertools.product([5, 10, 20, 30, 45, 60], [50, 200, 1000]):
        s, _ = tvc.run(P, hl, al)
        for src in ('hist', 'live'):
            m = (P.src == src).to_numpy(); sp = P.spread[m]
            e = tvc.proxy(s[m], sp.fillna(0)) - tvc.proxy(P.s_hat[m], sp.fillna(0)); st = tvc.stats(s[m], sp)
            rows.append(dict(sub=nm, hl=hl, alpha=al, src=src, dk=e.sum()/1e3, t=tvc.tt(e), ex5=e.sort_values().iloc[:-5].sum()/1e3, hc=st['hc'], dsh=st['dsh']))
R = pd.DataFrame(rows); R.to_csv('research/sf60_h5/subsets.csv', index=False)
W = R.pivot_table(index=['sub', 'hl', 'alpha'], columns='src', values=['dk', 't', 'ex5', 'hc']).round(2)
pd.set_option('display.width', 220); print(W.to_string())
