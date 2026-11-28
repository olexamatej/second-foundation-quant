"""Deadband on v2rs @60 MW: hours with |Ŝ| < T get size m (0 or 0.5). Reuses research/sf60_conf/conf.py harness.
  nice -n 19 uv run python -I research/sf60_deadband/db.py hist x research/sf60_deadband/out
  nice -n 19 uv run python -I research/sf60_deadband/db.py live
Pre-registered: T in {5,10}, m in {0,0.5}; 4 variants. PASS = hist paired t>=2, ex-top5>0, live not worse.
"""
import importlib.util, sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("conf", ROOT / "research/sf60_conf/conf.py")
C = importlib.util.module_from_spec(spec); sys.modules["conf"] = C; spec.loader.exec_module(C)
V = {"db5z": (5, 0.0), "db5h": (5, 0.5), "db10z": (10, 0.0), "db10h": (10, 0.5)}
def multipliers(df):
    a = df.reset_index(drop=True).s.abs().to_numpy()
    return {k: np.where(a < T, m, 1.0) for k, (T, m) in V.items()}
C.VARIANTS = list(V); C.multipliers = multipliers
if __name__ == "__main__":
    C.hist(Path(sys.argv[3])) if sys.argv[1] == "hist" else C.live()
