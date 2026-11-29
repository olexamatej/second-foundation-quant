"""Robustness of the FD candidates: sub-period t (r2 2025 / r2 2026 / r3 halves), gamma 5, regime split."""
import sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).parent)); import cand as C
h = C.h; K = 0.0195
reg = pd.read_parquet(Path(C.__file__).resolve().parents[2] / "data/opp180_meow/teams.parquet")
reg = reg[reg.team == "Meow"].set_index("day").regime
extra = {"C2' FD5 hourly": lambda x: 5 * x.fd, "C2'' FD20 hourly": lambda x: 20 * x.fd}
for name, f in list(C.CANDS.items())[:5] + list(extra.items()):
    d = f(h).fillna(0).values; q = h.q_us.fillna(0).values
    hist = pd.Series(d * (h.y.values - K * d)).groupby(h.day.values).sum()
    qn = np.clip(q + d, -180, 180); live = pd.Series(qn * (h.y.values + K * q - K * qn) - q * h.y.values).groupby(h.day.values).sum()
    s = pd.concat([hist[hist.index < "2026-11-23"], live[live.index >= "2026-11-23"]])
    per = {"r2_25": s[s.index < "2026-01-01"], "r2_26": s[(s.index >= "2026-01-01") & (s.index < "2026-11-23")],
           "r3_h1": s[(s.index >= "2026-11-23") & (s.index < "2027-03-12")], "r3_h2": s[s.index >= "2027-03-12"]}
    r3 = s[s.index >= "2026-11-23"]; rg = r3.groupby(reg.reindex(r3.index).values).mean()
    print(f"{name[:45]:45s} " + " ".join(f"{k} {v.mean():+6.0f}(t{C.tstat(v):+.1f})" for k, v in per.items()) +
          " | r3 by regime " + " ".join(f"{k}:{v:+.0f}" for k, v in rg.items()))
