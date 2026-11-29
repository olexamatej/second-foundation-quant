"""R2V6: conviction sizing q = min(cap, beta*|S|/(2K)) vs live H13-nonight, REPLAY on R2 live curves.
Inputs: research/sf_r5_nh/out/hours_base.pkl (base curve = released curve minus our logged orders, d_hat, s, realised,
net_act; hours 06-23 UTC, full logged 10-order books, 2025-07-31..2026-04-25) and hours.parquet (decoded crowd net).
PnL_h = n*(real' - pb), real' = real - Kown*(n - net_act) [- (m-1)*Kc*crowd for crowd xm proxy].
Run: .venv/bin/python -I research/deep_audit/r2v_R2V6/beta_size.py
"""
import pickle, sys
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from bot import strategy_v2 as v2  # noqa
from bot import strategy_v2rs as rs  # noqa
from bot._v2_backtest import clear_book  # noqa
NH = ROOT / "research/sf_r5_nh/out"
OUT = Path("/tmp/r2v_R2V6")
LO, HI, K0 = -500.0, 4000.0, v2.K_REAL
recs = pickle.load(open(NH / "hours_base.pkl", "rb"))
T = pd.DatetimeIndex([r["t"] for r in recs])
cr = pd.read_parquet(NH / "hours.parquet")
cr.index = pd.to_datetime(cr.day).dt.tz_localize("UTC") + pd.to_timedelta(cr.hour, "h")
crowd = cr.crowd.reindex(T).fillna(0.0).to_numpy()
s_all = np.array([r["s"] for r in recs]); real = np.array([r["real"] for r in recs])


def book(s, d, cap, beta, weak):
    if not np.isfinite(s) or s == 0:
        return []
    q = min(cap, beta * abs(s) / (2 * K0))
    na = 5
    off = rs.WEAK_OFF if (weak > 0 and abs(s) < weak) else rs.OFF
    return rs._tranches(s, d, q * 0.5, na, LO, HI, off) + rs._tranches(s, d, q * 0.5, 5, LO, HI, 0.0)


def run(cap, beta_vec):
    """returns per-hour (n, pb) of the book; beta_vec per hour."""
    n = np.zeros(len(recs)); pb = np.zeros(len(recs))
    for j, r in enumerate(recs):
        weak = 13.0 if r["day"] >= "2026-01-26" else 0.0  # live H13 from 01-26, as in prep.py
        bk = book(r["s"], r["d"], cap, beta_vec[j], weak)
        if not bk:
            continue
        _, p, fb = clear_book(r["p"], r["S"], r["D"], bk)
        n[j] = float(sum(f if o[0] == "buy" else -f for o, f in zip(bk, fb))); pb[j] = p
    return n, pb


net_act = np.array([r["net_act"] for r in recs])


def pnl(np_, kown, m=1, kc=0.029):
    n, pb = np_
    rp = real - kown * (n - net_act) - (m - 1) * kc * crowd
    return pd.Series(n * (rp - pb), index=T)


# walk-forward beta: OLS slope of hourly spread (real - DA clear of base+our book proxy -> use logged realised - base price)
spread = real - np.array([r["base"] for r in recs])  # realised minus re-cleared base DA (no own orders)
H = pd.DataFrame({"s": s_all, "y": spread, "day": [r["day"] for r in recs]}, index=T)
days = sorted(H.day.unique())


def wf_beta(window):
    b = {}
    for i, d in enumerate(days):
        prior = days[:i] if window is None else days[max(0, i - window):i]
        g = H[H.day.isin(prior)]
        if len(prior) < 20:
            b[d] = np.nan
            continue
        x, y = g.s.to_numpy(), g.y.to_numpy()
        sl = np.cov(x, y)[0, 1] / np.var(x, ddof=1)
        b[d] = float(np.clip(sl, 0.03, 1.0))
    return H.day.map(b).to_numpy()


if __name__ == "__main__":
    cache = {}
    BETAS = [0.1, 0.15, 0.25, 0.5, 1.0]
    wf = {"wf_exp": wf_beta(None), "wf_60": wf_beta(60)}
    for cap in (60.0, 180.0):
        for b in BETAS:
            cache[(cap, f"b{b}")] = run(cap, np.full(len(recs), b))
        for k, v in wf.items():
            cache[(cap, k)] = run(cap, np.nan_to_num(v, nan=1.0))  # first 20 days: live beta 1 (= baseline)
    pickle.dump(dict(cache=cache, wf=wf, T=T, crowd=crowd, real=real, net_act=net_act, days=days), open(OUT / "runs.pkl", "wb"))
    print("in-sample full-R2 slope", np.cov(H.s, H.y)[0, 1] / H.s.var())
    print("wf_exp beta quantiles", np.nanpercentile(wf["wf_exp"], [0, 25, 50, 75, 100]))
    print("wf_60 beta quantiles", np.nanpercentile(wf["wf_60"], [0, 25, 50, 75, 100]))
