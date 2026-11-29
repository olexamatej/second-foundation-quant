"""Task 3: live spread on live Ŝ (v2rb_shat, 2025-03-15..), calibration slope/intercept by 2-week block and hour block.
Same regression on the 2023-24 walk-forward v2rb Ŝ for reference."""
import numpy as np
import pandas as pd
from common import ROOT, cluster_ols, snap_live

BLOCKS = [("00-06", range(0, 7)), ("07-08", range(7, 9)), ("09-15", range(9, 16)), ("16-19", range(16, 20)), ("20-23", range(20, 24))]


def calib(df, label):
    X = np.c_[np.ones(len(df)), df.s_hat.to_numpy(float)]
    b, se = cluster_ols(X, df.spread.to_numpy(float), df.day.to_numpy())
    corr = np.corrcoef(df.s_hat, df.spread)[0, 1]
    hit = (np.sign(df.s_hat) == np.sign(df.spread)).mean()
    print(f"  {label:24s} n={len(df):5d} d={df.day.nunique():3d}  a {b[0]:+6.2f}±{1.96*se[0]:5.2f}  b {b[1]:+.3f}±{1.96*se[1]:.3f}"
          f"  corr {corr:+.3f} hit {hit:.3f}  mean Ŝ {df.s_hat.mean():+6.2f} mean spread {df.spread.mean():+6.2f} sd Ŝ {df.s_hat.std():5.1f}")


S = snap_live()
print(f"LIVE {S.day.min()}..{S.day.max()}  ({S.day.nunique()} days)")
calib(S, "all")
d0 = pd.Timestamp(S.day.min())
S["blk"] = ((pd.to_datetime(S.day) - d0).dt.days // 14)
for k, g in S.groupby("blk"):
    calib(g, f"2wk {g.day.min()}")
for nm, hrs in BLOCKS:
    calib(S[S.hour.isin(hrs)], f"hours {nm}")
days = sorted(S.day.unique())
cut = days[int(len(days) * 0.7)]
calib(S[S.day < cut], f"first 70% (<{cut})")
calib(S[S.day >= cut], f"last 30% (>={cut})")

H = pd.read_parquet(ROOT / "research/spring_check/wf_v2rb_feeds.parquet").dropna(subset=["s_hat", "spread"])
H["day"] = H["day"].astype(str)
print("\nHISTORY walk-forward v2rb Ŝ 2023-24")
calib(H, "all")
calib(H[H.month.isin([3, 4, 5])], "Mar-May")
for nm, hrs in BLOCKS:
    calib(H[H.hour.isin(hrs)], f"hours {nm}")
