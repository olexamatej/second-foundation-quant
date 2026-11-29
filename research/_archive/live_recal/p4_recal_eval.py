"""Task 4: walk-forward live calibration of Ŝ using only hours with day <= D-2, vs baseline live Ŝ (v2rs sizing).

PnL model (both live and history): q = min(cap, |Ŝ|/(2·K_REAL)), K_REAL = 0.0195 as in bot/strategy_v2 sizing;
pnl = sgn·q·spread − 0.028·q² (DA impact 0.0087 + imbalance 0.0195), full fill. The v2rs split book fills almost
always on the aggressive half; this ignores partial passive fills, so deltas reflect sizing/sign only.
"""
import numpy as np
import pandas as pd
from common import K_SELF, ROOT, snap_live, tstat

K_SIZE = 0.0195
WIN, MIN_DAYS = 56, 10
HIST_B = 0.566  # history calibration slope of v2rb Ŝ (p3, in-sample on 2023-24, i.e. data before live)
BLOCKS = {h: b for b, hrs in enumerate([range(0, 7), range(7, 9), range(9, 16), range(16, 20), range(20, 24)]) for h in hrs}


def ols(x, y, intercept=True):
    if intercept:
        X = np.c_[np.ones(len(x)), x]
        a, b = np.linalg.lstsq(X, y, rcond=None)[0]
        return a, b
    return 0.0, float(x @ y / (x @ x))


def recal(df: pd.DataFrame, variant: str) -> np.ndarray:
    """Return Ŝ' aligned with df, each day fitted on hours with day in [D-1-WIN, D-2]."""
    out = df.s_hat.to_numpy(float).copy()
    if variant == "hist_scale":
        return out * HIST_B
    dd = pd.to_datetime(df.day)
    days = sorted(dd.unique())
    for D in days:
        m_tr = (dd <= D - pd.Timedelta(days=2)) & (dd > D - pd.Timedelta(days=2 + WIN))
        if dd[m_tr].nunique() < MIN_DAYS:
            continue
        tr = df[m_tr.to_numpy()]
        m_te = (dd == D).to_numpy()
        s = df.s_hat.to_numpy(float)[m_te]
        if variant == "affine":
            a, b = ols(tr.s_hat.to_numpy(float), tr.spread.to_numpy(float))
            out[m_te] = a + np.clip(b, 0.0, 1.5) * s
        elif variant == "scale":
            _, b = ols(tr.s_hat.to_numpy(float), tr.spread.to_numpy(float), False)
            out[m_te] = np.clip(b, 0.2, 1.5) * s
        elif variant == "scale_block":
            blk_te = df.hour.to_numpy()[m_te]
            for k in range(5):
                tb = tr[tr.hour.map(BLOCKS) == k]
                _, b = ols(tb.s_hat.to_numpy(float), tb.spread.to_numpy(float), False)
                mk = np.array([BLOCKS[h] == k for h in blk_te])
                out[np.flatnonzero(m_te)[mk]] = np.clip(b, 0.2, 1.5) * s[mk]
        elif variant == "bias":
            out[m_te] = s + float((tr.spread - tr.s_hat).mean())
    return out


def pnl(s, spread, cap):
    q = np.minimum(cap, np.abs(s) / (2 * K_SIZE))
    return np.sign(s) * q * spread - K_SELF * q ** 2


def evaluate(df, label):
    print(f"\n=== {label}: {df.day.min()}..{df.day.max()} ({df.day.nunique()} days) ===")
    days = sorted(df.day.unique())
    ho = set(days[int(len(days) * 0.7):])
    rows = []
    for v in ["affine", "scale", "scale_block", "bias", "hist_scale"]:
        sv = recal(df, v)
        for cap in (60.0, 180.0):
            base = pd.Series(pnl(df.s_hat.to_numpy(float), df.spread.to_numpy(float), cap)).groupby(df.day.to_numpy()).sum()
            new = pd.Series(pnl(sv, df.spread.to_numpy(float), cap)).groupby(df.day.to_numpy()).sum()
            dlt = new - base
            h = dlt[dlt.index.isin(ho)]
            rows.append(dict(variant=v, cap=int(cap), base_day=base.mean(), delta_day=dlt.mean(), t=tstat(dlt),
                             pos=(dlt > 0).mean(), zero=(dlt == 0).mean(), ho_delta=h.mean(), ho_t=tstat(h), ho_n=len(h)))
    print(pd.DataFrame(rows).to_string(index=False, float_format=lambda x: f"{x:,.2f}"))


S = snap_live()
evaluate(S, "LIVE snapshot (v2rb_shat)")
H = pd.read_parquet(ROOT / "research/spring_check/wf_v2rb_feeds.parquet").dropna(subset=["s_hat", "spread"])
H["day"] = H["day"].astype(str)
H = H[["day", "hour", "s_hat", "spread"]].reset_index(drop=True)
evaluate(H, "HISTORY 2023-24 walk-forward v2rb Ŝ")
evaluate(H[pd.to_datetime(H.day).dt.month.isin([3, 4, 5])].reset_index(drop=True), "HISTORY Mar-May only")
print("\nVariants tried: 5 (affine, scale, scale_block, bias, hist_scale) x 2 caps; window 56 d, min 10 d, fixed a priori.")
