"""History PnL (leaders60 gate engine, 60 MW) + live proxy for H6 segment arms. Run seg.py first."""
import sys, importlib.util, numpy as np, pandas as pd
from pathlib import Path
HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[1]
ARMS = ['cal', 'shr50', 'shr0']
def tstat(d): return d.mean() / (d.std() / np.sqrt(len(d)))
def summ(d): return f'Δ {d.sum()/1e3:+7.1f}k t {tstat(d):+.2f} ex5 {d.sort_values().iloc[:-5].sum()/1e3:+7.1f}k n {len(d)}'
if sys.argv[1:] == ['live']:
    L = pd.read_parquet(HERE / 'out/live_adj.parquet')
    def pnl(s):
        q = np.sign(s) * np.minimum(60, np.abs(s) / 0.039); return (q * L.y - 0.02 * q * q).groupby(L.day).sum()
    B = pnl(L.s); print('live base proxy k', round(B.sum() / 1e3))
    for k in ARMS:
        for sg in ('night', 'wkend', 'both'):
            s = L.s.copy(); m = (L.seg == sg) if sg != 'both' else L.seg.isin(['night', 'wkend'])
            s[m] = L[k][m].fillna(L.s[m]); print(f'{k:6s} {sg:5s}', summ(pnl(s) - B))
    sys.exit()
_sp = importlib.util.spec_from_file_location('leaders_bt', ROOT / 'research/leaders60/bt.py')
Lb = importlib.util.module_from_spec(_sp); sys.modules['leaders_bt'] = Lb; _sp.loader.exec_module(Lb)
A = pd.read_parquet(HERE / 'out/hist_adj.parquet')
_o = Lb.s_adj
def s_adj(name, s, h, L24, mh):
    if name.startswith('h6'):
        k, sg = name[3:].split('_'); r = A.loc[Lb._G['t']] if Lb._G['t'] in A.index else None
        if r is None or not (r.seg == sg or (sg == 'both' and r.seg != 'other')) or not np.isfinite(r[k]): return s
        return float(r[k])
    return _o(name, s, h, L24, mh)
Lb.s_adj = s_adj
_settle = Lb.settle
def settle(job):
    rec = Lb._G['rec']; out = []
    for t, g in rec.groupby('delivery_utc', sort=True):
        Lb._G['t'] = t; Lb._G['rec'] = g; _, _, d = _settle(job); out.append(d)
    Lb._G['rec'] = rec; d = pd.concat(out).groupby('day', as_index=False).sum()
    return job[0], job[1], d
if __name__ == '__main__':
    Lb.settle = settle
    V = ['base'] + [f'h6_{k}_{sg}' for k in ARMS for sg in ('night', 'wkend', 'both')]
    sys.argv = [sys.argv[0], '--limits', '60', '--out', str(HERE / 'out/bt'), '--procs', '10', '--variants', *V]
    Lb.main()
    b = pd.read_csv(HERE / 'out/bt/base_60.csv').set_index('day').pnl
    for v in V[1:]:
        print(f'{v:16s}', summ(pd.read_csv(HERE / f'out/bt/{v}_60.csv').set_index('day').pnl - b))
