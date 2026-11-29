"""Frozen live model (bot code path, strategy_v2r.predict) on rebuilt live briefs vs logged live Ŝ_v2r."""
import json, sys, time
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(Path(__file__).parent))
from bot import _v1_core as v1, strategy_v2r as v2r
import livedata as ld

lg = pd.DataFrame([json.loads(l) for l in open(sys.argv[1] if len(sys.argv) > 1 else "/tmp/sfvm/v2rb_shat.jsonl")])
lg["t"] = pd.to_datetime(lg.delivery_utc, utc=True); lg = lg.drop_duplicates("t", keep="last").set_index("t").s_hat
hs = v1.history_spreads(); allsp = pd.concat([hs, ld.live_spreads()[["delivery_utc", "spread"]]], ignore_index=True)
res = []
for day in sorted(lg.index.floor("D").unique()):
    gate = day - pd.Timedelta(hours=12)
    sp = allsp[allsp.delivery_utc < gate]
    p = v2r.predict(ld.brief(day), sp)
    if p is not None:
        res.append(p.set_index("delivery_utc").s_hat)
S = pd.concat(res); j = S.index.intersection(lg.index)
print("days", len(res), "hours", len(j), "corr %.4f" % np.corrcoef(S[j], lg[j])[0, 1], "mae %.3f" % np.abs(S[j] - lg[j]).mean())
d = (S[j] - lg[j]).abs().groupby(j.floor("D")).mean(); print(d.sort_values().tail(8))
S.to_frame("s").to_parquet("/tmp/sfrefit2/shat_frozen.parquet")
