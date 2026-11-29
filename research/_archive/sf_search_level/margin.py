"""Extra family (≤10 min): evening scarcity margin = thermal_announced − evening net load (gate outlook), plus
day-level × weekend interaction. Same ridge recipe / gate rules as cands.py, scored with grid.evaluate (proxy)."""
import sys, glob
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "research/sf60_refit2"))
from bot import backtest as bk
import livedata as ld
from cands import P, D, ridge_level, to_hours
import grid

arch = bk.newest_archive(bk.DEFAULT_HISTORY)
o = pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(str(arch / "outlook_hourly/*.parquet")))])
o.index = pd.to_datetime(o.delivery_utc, utc=True)
lo = pd.DataFrame(list(ld.round_data()[0].values())); lo.index = pd.to_datetime(lo.delivery_utc, utc=True)
th = pd.concat([o.thermal_announced_mw, lo.thermal_announced_mw.astype(float)]); th = th[~th.index.duplicated(keep="last")]
P["margin"] = th.reindex(P.index).to_numpy() - P.netload
ev = P[P.h >= 16].groupby("day")
D["margin_ev"] = ev.margin.mean(); D["margin_min"] = P.groupby("day").margin.min()
D["tight"] = -np.minimum(D.margin_ev - D.margin_ev.rolling(60, min_periods=20).quantile(0.2).shift(2), 0)  # tightness vs trailing 20th pct
D["wn_x_we"] = D.wind * D.wkend
from explore import W
for w, (a, b) in W.items():
    x = D.loc[a:b]; print(w, " ".join(f"{f} res {x[f].corr(x.res):+.3f}/ev {x[f].corr(x.res_ev):+.3f}" for f in ("margin_ev", "margin_min", "tight")))
C = {}
for Wd in (90, 180):
    C[f"E_margin_w{Wd}_c10"] = to_hours(P, ridge_level(D, "res_ev", ["margin_ev"], Wd, cap=10), range(16, 24))
    C[f"E_margin_tight_w{Wd}_c10"] = to_hours(P, ridge_level(D, "res_ev", ["margin_ev", "tight"], Wd, cap=10), range(16, 24))
    C[f"L_margin_w{Wd}_c10"] = to_hours(P, ridge_level(D, "res", ["margin_min"], Wd, cap=10))
    C[f"L_wn_wex_w{Wd}_c10"] = to_hours(P, ridge_level(D, "res", ["wind", "netload", "wkend", "wn_x_we"], Wd, cap=10))
R = [grid.evaluate(k, v)[0] for k, v in C.items()]
T = pd.DataFrame(R).set_index("cand"); pd.set_option("display.width", 300); pd.set_option("display.max_columns", 40)
print(T[[c for c in T.columns if c.endswith(" t")]].round(2).to_string())
print(T[[c for c in T.columns if c.endswith("Δk")]].round(0).to_string())
print(T[[c for c in T.columns if c.endswith("ex5")]].round(0).to_string())
