"""Live 2025 analytic proxy (as research/sf60_level): Ŝ_live = logged Ŝ_v2r + v2rb shift; q = sgn·min(cap,|Ŝ|/2K), pnl = q·spread − K q²,
cap 20 MW before 07-31, 60 MW after. Same tilt definitions as tilt_bt.py. Usage: .venv/bin/python -I research/sf_re_re3/tilt_live.py /tmp/sfm"""
import importlib.util, sys
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]
sys.argv = [sys.argv[0], sys.argv[1] if len(sys.argv) > 1 else "/tmp/sfm"]
sp = importlib.util.spec_from_file_location("lvl", ROOT / "research/sf60_level/level.py"); lvl = importlib.util.module_from_spec(sp); sp.loader.exec_module(lvl)
sp = importlib.util.spec_from_file_location("tb", ROOT / "research/sf_re_re3/tilt_bt.py"); tb = importlib.util.module_from_spec(sp); sp.loader.exec_module(tb)
K = 0.0195
lv = lvl.live().dropna(subset=["s", "spread"]).copy()
lv["delivery_utc"] = lv.day + pd.to_timedelta(lv.hour, unit="h")
pr = lv[["delivery_utc", "spread"]].copy()
lf = tb.level_feats(pr, list(lv.delivery_utc))
cap = np.where(lv.day >= pd.Timestamp("2025-07-31", tz="UTC"), 60.0, 20.0)
def pnl(s):
    q = np.sign(s) * np.minimum(cap, np.abs(s) / (2 * K)); return q * lv.spread.to_numpy() - K * q * q
base = pnl(lv.s.to_numpy())
rows = []
for v in tb.VARIANTS[1:]:
    s2 = np.array([tb.s_adj(v, s, h, lf.get(d, {}), None) for s, h, d in zip(lv.s, lv.hour, lv.day)])
    d = pd.Series(pnl(s2) - base).groupby(lv.day.to_numpy()).sum()
    for nm, m in [("all", d.index > pd.Timestamp(0, tz="UTC")), ("20MW", d.index < pd.Timestamp("2025-07-31", tz="UTC")), ("60MW", d.index >= pd.Timestamp("2025-07-31", tz="UTC"))]:
        x = d[m]
        rows.append(dict(variant=v, set=nm, n=len(x), d_k=x.sum() / 1e3, t=x.mean() / (x.std() / np.sqrt(len(x))), ex5=x.sort_values().iloc[:-5].sum() / 1e3))
R = pd.DataFrame(rows)
print(f"live days {lv.day.nunique()} ({lv.day.min():%F}..{lv.day.max():%F})")
print(R.pivot_table(index="variant", columns="set", values=["d_k", "t"]).round(2).to_string())
R.to_csv(ROOT / "research/sf_re_re3/live_proxy.csv", index=False)
