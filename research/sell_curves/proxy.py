"""Linear-proxy increment of curve-feature day tilts over the master book (same book/score as reclear3_nightjump/proxy.py):
  base day q = clip(0.641*S + 2*shape14 + 80*z*w(h), +-180), night q = clip(40*z, +-180); pnl = q*(y + K*q_us - K*q).
Candidate: q' = clip(q_base_unclipped + dq, +-180), dq = -c * clip(x_{D-1}, -2, 2) on hours H, x = gate-legal curve feature
z-score (trailing 60 curve days, curve of D-1). Only days with a D-1 curve are scored.
  .venv/bin/python -I research/sell_curves/proxy.py > research/sell_curves/out_proxy.txt
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, pandas as pd
from common import ev, TMP

m = pd.read_parquet(TMP / "hourly.parquet")
D = pd.read_parquet(TMP / "days.parquet")
D.index = D.index.strftime("%Y-%m-%d")
h, z = m.h.to_numpy(), m.z.to_numpy()
w = np.where(h < 12, 1.0, np.where(h < 18, 0.5, 0.0))
q0 = np.where(h < 6, 40 * z, 0.641 * m.S.to_numpy() + 2.0 * m["shape"].to_numpy() + 80 * z * w)
base = np.clip(q0, -180, 180)

CANDS = {  # name: (feature column, sign, c MW/sd, hours)
    "cheap0 c20 06-23": ("cheap0_d_z_l1", -1, 20, "day"),
    "cheap0 c40 06-23": ("cheap0_d_z_l1", -1, 40, "day"),
    "cheap0 c20 24h": ("cheap0_d_z_l1", -1, 20, "all"),
    "cheap0 raw-z c20 06-23": ("cheap0_d_l1", -1, 20, "day"),      # raw level, z-scored on the whole sample (not gate-legal scale; diagnostic)
    "cheap0 change c20 06-23": ("cheap0_d_z_ch", -1, 20, "day"),
    "sl500 c20 06-23 (July-only signal)": ("sl500_d_z_l1", +1, 20, "day"),
    "cp c20 06-23": ("cp_d_z_l1", +1, 20, "day"),
    "asym500 c20 06-23": ("asym500_d_z_l1", +1, 20, "day"),
}
PER = [("arch23", "2023-01-01", "2024-01-01"), ("arch24", "2024-01-01", "2025-01-01"), ("r1 (05-16..)", "2025-01-01", "2025-07-31"),
       ("r2", "2025-07-31", "2026-11-23"), ("HIST arch+r1+r2", "2023-01-01", "2026-11-23"),
       ("r3 ..04-04", "2026-11-23", "2027-04-05"), ("r3 04-05..06-30", "2027-04-05", "2027-07-01"),
       ("r3 May-Jun", "2027-05-01", "2027-07-01"), ("r3 OOS 07-01..07-30", "2027-07-01", "2027-07-31"),
       ("r3 07-31..latest", "2027-07-31", "9999"), ("R3 all", "2026-11-23", "9999")]
sell = D.sell.astype(bool)
print(f"hours {len(m)}, days {m.day.nunique()} {m.day.min()}..{m.day.max()}")
for K in (0.0195, 0.03):
    b0 = ev.day_pnl(m, base, K)
    print(f"\n===== K {K}")
    for nm, (col, sg, c, hrs) in CANDS.items():
        x = m.day.map(D[col]).to_numpy(float)
        if col == "cheap0_d_l1":
            x = (x - np.nanmean(x)) / np.nanstd(x)
        okd = pd.Series(np.isfinite(x)).groupby(m.day.to_numpy()).all()
        dq = sg * c * np.clip(np.nan_to_num(x), -2, 2) * ((h >= 6) if hrs == "day" else 1)
        dd = (ev.day_pnl(m, np.clip(q0 + dq, -180, 180), K) - b0)[okd]
        print(f"--- {nm}")
        for p, a, b in PER:
            s_ = dd[(dd.index >= a) & (dd.index < b)]
            if len(s_) < 10:
                continue
            st = ev.stat(s_)
            sv = s_[sell.reindex(s_.index).fillna(False).values]
            print(f"  {p:20s} n{st['n']:4d} {ev.fmt(st)} | SELL days n{len(sv)} {sv.mean():+6.0f}")
