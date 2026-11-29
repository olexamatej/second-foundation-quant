"""Weekend/Sunday size multipliers on v2rs @60 MW via research/sf60_conf/conf.py harness (see PREREG.md).
  nice -n 19 uv run python -I research/sf_weekend/wk.py hist x research/sf_weekend/out
  nice -n 19 uv run python -I research/sf_weekend/wk.py live
  uv run python -I research/sf_weekend/wk.py years research/sf_weekend/out
"""
import importlib.util, sys
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("conf", ROOT / "research/sf60_conf/conf.py")
C = importlib.util.module_from_spec(spec); sys.modules["conf"] = C; spec.loader.exec_module(C)
V = {"sun05": ({6}, 0.5), "sun0": ({6}, 0.0), "wkd05": ({5, 6}, 0.5), "wkd0": ({5, 6}, 0.0)}
def multipliers(df):
    dow = pd.to_datetime(df.reset_index(drop=True).day).dt.dayofweek.to_numpy()
    return {k: np.where(np.isin(dow, list(D)), m, 1.0) for k, (D, m) in V.items()}
C.VARIANTS = list(V); C.multipliers = multipliers
def years(out):
    b = pd.read_csv(Path(out) / "base_60.csv"); d = pd.to_datetime(b.day)
    b["y"] = d.dt.year; b["seg"] = np.select([d.dt.dayofweek == 6, d.dt.dayofweek == 5], ["sun", "sat"], "wkday")
    t = b.pivot_table(index="y", columns="seg", values="pnl", aggfunc=["sum", "count", "mean"]) 
    print((t / 1).round(0).to_string())
if __name__ == "__main__":
    {"hist": lambda: C.hist(Path(sys.argv[3])), "live": C.live, "years": lambda: years(sys.argv[2])}[sys.argv[1]]()
