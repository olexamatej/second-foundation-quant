"""History gate-engine test (leaders60 harness) of midday solar overlays: Ŝ' = Ŝ + κ·x_D in 08-14 UTC.
x = morn_err1 (D-1 08-10 UTC mean solar fc minus actual / installed) or short7 (7-day trailing midday fc bias, D-2 back).
  uv run python -I research/sf60_a4/bt_a4.py
"""
import sys, json, time
from multiprocessing import Pool
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[1]
import importlib.util
_sp = importlib.util.spec_from_file_location('leaders_bt', ROOT / 'research/leaders60/bt.py')
L = importlib.util.module_from_spec(_sp); sys.modules['leaders_bt'] = L; _sp.loader.exec_module(L)
P = pd.read_parquet(HERE / 'panel_hist.parquet')
X = {c: {d.strftime('%Y-%m-%d'): v for d, v in P[c].items() if np.isfinite(v)} for c in ('morn_err1', 'short7')}
_orig = L.s_adj
def s_adj(name, s, h, L24, mh):
    if name.startswith('a4'):
        c, k = name[2:].split('_')
        v = X[{'m': 'morn_err1', 's': 'short7'}[c]].get(L._G['day'], 0.0) if 8 <= h <= 14 else 0.0
        return s + float(k) * v
    return _orig(name, s, h, L24, mh)
L.s_adj = s_adj
_settle = L.settle
def settle(job):
    # inject current day into globals via patched groupby loop: re-implement minimal wrapper
    name, limit, n = job
    rec = L._G['rec']; out = []
    full = rec
    for day, g in full.groupby('day', sort=True):
        L._G['day'] = day; L._G['rec'] = g
        _, _, d = _settle(job); out.append(d)
    L._G['rec'] = full
    return name, limit, pd.concat(out, ignore_index=True)
if __name__ == '__main__':
    L.settle = settle
    sys.argv = [sys.argv[0], '--limits', '60', '--out', str(HERE / 'out'), '--procs', '7', '--variants', 'base',
                'a4m_15', 'a4m_30', 'a4m_60', 'a4s_30', 'a4s_60']
    L.main()
