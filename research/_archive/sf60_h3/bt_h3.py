"""History gate-engine test (leaders60 harness, 60 MW): Ŝ' = Ŝ + shift_D (all hours), shift from model.py OOF.
  .venv/bin/python -I research/sf60_h3/bt_h3.py
"""
import sys, json
from pathlib import Path
import pandas as pd
HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[1]
import importlib.util
_sp = importlib.util.spec_from_file_location('leaders_bt', ROOT / 'research/leaders60/bt.py')
L = importlib.util.module_from_spec(_sp); sys.modules['leaders_bt'] = L; _sp.loader.exec_module(L)
SH = json.load(open(HERE / 'shifts.json'))
ARMS = ['dwind_l0.1', 'ridge_live_l1.0', 'dwind_dnet_l1.0']
_orig = L.s_adj
def s_adj(name, s, h, L24, mh):
    if name.startswith('h3:'):
        a, k = name[3:].rsplit('x', 1)
        return s + float(k) * SH[a]['hist'].get(str(L._G['day'])[:10], 0.0)
    return _orig(name, s, h, L24, mh)
L.s_adj = s_adj
_settle = L.settle
def settle(job):
    full = L._G['rec']; out = []
    for day, g in full.groupby('day', sort=True):
        L._G['day'] = day; L._G['rec'] = g
        _, _, d = _settle(job); out.append(d)
    L._G['rec'] = full
    return job[0], job[1], pd.concat(out, ignore_index=True)
if __name__ == '__main__':
    L.settle = settle
    sys.argv = [sys.argv[0], '--limits', '60', '--out', str(HERE / 'out'), '--procs', '7', '--variants', 'base',
                *[f'h3:{a}x{k}' for a in ARMS for k in (1, 2)]]
    L.main()
