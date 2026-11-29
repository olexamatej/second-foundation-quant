"""sf_leaders_q1 copy of sf_r3/arms.py writing /tmp/sfrefit2/q1_arms.parquet (live days after 02-25). Frozen live model on rebuilt gate briefs, per live day D in [A, B): Ŝ_v2r (lag1 ON), Ŝ_v2 (lag1 OFF = overlay
zeroed, the same thing the VM nolag1 snapshot did via _v2r_core.overlay -> 0) and thermal_merit.spread_adjustment
(the bot's thermal-nuc term). -> /tmp/sfrefit2/q1_arms.parquet. Usage: arms.py 2025-08-01 2025-11-23"""
import sys
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "research/sf60_refit2"))
from bot import _v1_core as v1, strategy_v2r as v2r, thermal_merit as tm
import livedata as ld

A, B = (pd.Timestamp(x, tz="UTC") for x in sys.argv[1:3])
allsp = pd.concat([v1.history_spreads(), ld.live_spreads()[["delivery_utc", "spread"]]], ignore_index=True)
res, miss = [], []
for day in pd.date_range(A, B - pd.Timedelta(days=1), freq="D"):
    b = ld.brief(day)
    if len(b["outlook"]) < 24 or "_forecasts" not in b:
        miss.append(str(day.date())); continue
    sp = allsp[allsp.delivery_utc < day - pd.Timedelta(hours=12)]
    p = v2r.predict(b, sp)
    if p is None:
        miss.append(str(day.date())); continue
    try:
        th = tm.spread_adjustment(b, sp)
    except Exception as e:
        th = np.zeros(24); print("thermal fail", day.date(), type(e).__name__)
    res.append(pd.DataFrame({"on": p.s_hat.to_numpy(), "off": p.s_v2.to_numpy(), "th": th}, index=pd.DatetimeIndex(p.delivery_utc)))
S = pd.concat(res); S.to_parquet("/tmp/sfrefit2/q1_arms.parquet")
print("days", S.index.floor("D").nunique(), "missing", miss)
