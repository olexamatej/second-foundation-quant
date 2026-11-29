"""Round 2 linear-proxy increment of curve-implied-DA-move tilts over the master book (same book/score as proxy.py):
  base day q = clip(0.641*S + 2*shape14 + 80*z*w(h), +-180), night q = clip(40*z, +-180); pnl = q*(y + K*q_us - K*q).
Pre-registered (sign from the 2023-24 screen: high curve-implied DA rise -> lower spread -> sell):
  P1 day   : dq = -20*clip(impB_z, -2, 2) on 06-23 (impB_z = trailing-60d z of the day-mean curve-implied DA move)
  P2 hourly: dq_h = -20*clip(impA_h / 29, -2, 2) on 06-23 (29 = pooled 2023-24 sd of impA_h)
  P3 SELL-gate: P1 applied only when it shortens (dq<0) - the asymmetric SELL-day fix variant
  C1 control: nonlin_z, sign + (r3-in-sample direction; hist opposite) - expected to fail
Only days with a D-1 curve are scored (curves end 2027-09-21 -> target days end 09-22). No network.
  .venv/bin/python -I research/sell_curves/proxy2.py > research/sell_curves/out2_proxy.txt
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, pandas as pd
from common2 import ev, TMP

m = pd.read_parquet(TMP / "hourly_c.parquet")
D = pd.read_parquet(TMP / "days2.parquet"); D.index = D.index.strftime("%Y-%m-%d")
h, z = m.h.to_numpy(), m.z.to_numpy()
w = np.where(h < 12, 1.0, np.where(h < 18, 0.5, 0.0))
q0 = np.where(h < 6, 40 * z, 0.641 * m.S.to_numpy() + 2.0 * m["shape"].to_numpy() + 80 * z * w)
base = np.clip(q0, -180, 180)
day = (h >= 6)


def dq_of(nm):
    if nm == "P2":
        x = m.impA.to_numpy(float)
        return -20 * np.clip(np.nan_to_num(x / 29.0), -2, 2) * day, np.isfinite(x) | ~day
    col, sg = {"P1": ("impB_z", -1), "P3": ("impB_z", -1), "C1": ("nonlin_z", +1)}[nm]
    x = m.day.map(D[col]).to_numpy(float)
    dq = sg * 20 * np.clip(np.nan_to_num(x), -2, 2) * day
    if nm == "P3":
        dq = np.minimum(dq, 0.0)
    return dq, np.isfinite(x)


PER = [("arch 23-07..24", "2023-07-01", "2025-01-01"), ("r1 05-17..07-30", "2025-01-01", "2025-07-31"),
       ("r2", "2025-07-31", "2026-11-23"), ("HIST arch+r1+r2", "2023-07-01", "2026-11-23"),
       ("r3 ..04-04", "2026-11-23", "2027-04-05"), ("r3 04-05..06-30", "2027-04-05", "2027-07-01"),
       ("r3 May-Jun", "2027-05-01", "2027-07-01"), ("r3 OOS 07-01..09-22", "2027-07-01", "2027-09-23"),
       ("R3 all ..09-22", "2026-11-23", "9999")]
sell = D.sell.astype(bool)
print(f"hours {len(m)}, days {m.day.nunique()} {m.day.min()}..{m.day.max()}; S_hat from 2023-07")
for K in (0.0195, 0.03):
    b0 = ev.day_pnl(m, base, K)
    print(f"\n===== K {K}")
    for nm in ("P1", "P2", "P3", "C1"):
        dq, okh = dq_of(nm)
        okd = pd.Series(okh).groupby(m.day.to_numpy()).all()
        dd = (ev.day_pnl(m, np.clip(q0 + dq, -180, 180), K) - b0)[okd]
        print(f"--- {nm}")
        for p, a, b in PER:
            s_ = dd[(dd.index >= a) & (dd.index < b)]
            if len(s_) < 10:
                continue
            st = ev.stat(s_)
            sv = s_[sell.reindex(s_.index).fillna(False).values]
            print(f"  {p:22s} n{st['n']:4d} {ev.fmt(st)} | SELL n{len(sv)} {sv.mean():+6.0f}")
