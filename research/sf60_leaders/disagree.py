"""60 MW days where the leaders' consensus side (median beta of 4 leaders on full-buy) differs from ours:
which gate-time feature points to the leaders' side?  nice -n 19 uv run python -I research/sf60_leaders/disagree.py"""
import sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).parent))
from hourly import spreads, published, features, L, US
S, U, DA = spreads(); P, cap = published(); F = features(S, U, DA)
days = [d for d in S.index if cap.get(d) == 60 and S.loc[d].notna().all()]
fb = 60 * S.loc[days].sum(axis=1)
beta = P.loc[days, L].div(fb, axis=0)
lead = np.sign(beta.median(axis=1).clip(-1.5, 1.5)) * np.sign(fb)   # leaders' net side
ours = np.sign(U.loc[days].sum(axis=1))
X = pd.DataFrame({"fb": fb / 1e3, "lead_side": lead, "our_side": ours, "lead_pnl": P.loc[days, L].mean(axis=1) / 1e3,
                  "our_pnl": P.loc[days, US] / 1e3}).join(F.loc[days, ["am1", "d2", "ew7", "dachg", "da1"]])
X["gap"] = X.lead_pnl - X.our_pnl
pd.set_option("display.width", 200)
dis = X[X.lead_side != X.our_side]
print(dis.round(1).to_string())
print(f"\ndisagree days {len(dis)}/{len(X)}  gap there {dis.gap.sum():.0f}k  gap total {X.gap.sum():.0f}k")
for k in ["am1", "d2", "ew7", "dachg"]:
    print(k, "agrees with leaders on disagree days:", round(float((np.sign(dis[k]) == dis.lead_side).mean()), 2),
          "| with leaders all days:", round(float((np.sign(X[k]) == X.lead_side).mean()), 2))
print("leaders long share all days:", round(float((X.lead_side > 0).mean()), 2), " ours:", round(float((X.our_side > 0).mean()), 2))
