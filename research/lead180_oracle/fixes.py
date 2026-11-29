"""Proxy-test gate-legal fixes for the leaks found in breakdown.py.

Samples
  r3 logged : our actual hourly PnL at 180 MW (krejzac mirror), 2026-11-23..
  r2 logged : our actual hourly PnL at 60 MW, 2025-07-31..2026-11-22
  r1 proxy  : 2025-01-01..2025-07-30, live-recomputed S_final (data/shat_full.parquet) through a linear book
              q = min(60, |S|/(2K)) with the bot's no-night rule; pnl = sign(S)·q·y − K_own·q² (K 0.0195)
Fixes act on hours only (drop / scale), so on logged samples the proxy is pnl_fix = pnl·w (w in [0,1]).
Removing volume also removes own impact, so on logged PnL this is mildly conservative for drops/shrinks.
"""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
K = 0.0195


def samples() -> dict[str, pd.DataFrame]:
    H = pd.read_parquet(ROOT / "data/lead180_oracle/hourly.parquet")
    H = H[H.y.notna()].copy()
    H["pnl"] = H.pnl.astype(float).fillna(0.0)
    H["net"] = H.net.astype(float).fillna(0.0)
    out = {r: H[H.rnd == r][["day", "hour", "y", "net", "pnl"]].copy() for r in ("r2", "r3")}
    S = pd.read_parquet(ROOT / "data/shat_full.parquet")
    S = S[S.spread.notna() & (S.day < "2025-07-31")].copy()
    S["hour"] = S.delivery_utc.dt.hour
    q = np.minimum(60.0, S.s_final.abs() / (2 * K))
    q = np.where(S.hour < 6, 0.0, q)
    S["net"] = np.sign(S.s_final) * q
    S["y"] = S.spread
    S["pnl"] = S.net * S.y - K * S.net**2
    out["r1p"] = S[["day", "hour", "y", "net", "pnl"]]
    return {k: v.reset_index(drop=True) for k, v in out.items()}


def eve_off(d):
    return np.where(d.hour >= 19, 0.0, 1.0)


def eve_sell_off(d):
    return np.where((d.hour >= 19) & (d.net < 0), 0.0, 1.0)


def eve_half(d):
    return np.where(d.hour >= 19, 0.5, 1.0)


def qcap(Q):
    def f(d):
        a = d.net.abs()
        return np.where(a > Q, Q / a.clip(lower=1e-9), 1.0)
    f.__name__ = f"qcap{Q}"
    return f


def qcap_frac(fr):
    """Cap |net| at a fraction of the round cap (60 or 180)."""
    def f(d):
        cap = 180.0 if d.day.iloc[0] >= "2026-11-23" else 60.0
        Q = fr * cap
        a = d.net.abs()
        return np.where(a > Q, Q / a.clip(lower=1e-9), 1.0)
    f.__name__ = f"qcapfrac{fr}"
    return f


def late_off(d):
    """Keep only 06-14 UTC, the blocks with r2 S-y t >= 1.8 (selected on r2 slopes, absorb.py)."""
    return np.where(d.hour >= 15, 0.0, 1.0)


def mid_buy_off(d):
    return np.where((d.hour >= 10) & (d.hour <= 13) & (d.net > 0), 0.0, 1.0)


def combo(*fs):
    def f(d):
        w = np.ones(len(d))
        for g in fs:
            w = w * g(d)
        return w
    f.__name__ = "+".join(g.__name__ for g in fs)
    return f


def evaluate(d: pd.DataFrame, f) -> dict:
    w = f(d)
    delta = (d.pnl * (w - 1.0)).groupby(d.day).sum()
    days = pd.Index(sorted(d.day.unique()))
    delta = delta.reindex(days, fill_value=0.0)
    m = delta.mean()
    t = m / delta.std(ddof=1) * np.sqrt(len(delta)) if delta.std() > 0 else np.nan
    ex5 = delta.sort_values().iloc[:-5].sum()
    by_m = delta.groupby(delta.index.str[:7]).mean()
    return dict(n=len(delta), d_eur=m, t=t, total_k=delta.sum() / 1e3, ex5_k=ex5 / 1e3,
                pos_months=int((by_m > 0).sum()), months=len(by_m), months_str=" ".join(f"{v:+.0f}" for v in by_m))


if __name__ == "__main__":
    pd.set_option("display.width", 250)
    pd.set_option("display.max_colwidth", 120)
    S = samples()
    fixes = [eve_off, eve_sell_off, eve_half, qcap(20), qcap(30), qcap(40), qcap_frac(0.15), qcap_frac(0.25),
             late_off, mid_buy_off, combo(eve_sell_off, qcap(30)), combo(eve_off, qcap(30))]
    rows = []
    for f in fixes:
        for name, d in S.items():
            rows.append(dict(fix=f.__name__, sample=name, **evaluate(d, f)))
    R = pd.DataFrame(rows)
    print(R.round(2).to_string(index=False))
    # Tier B z over hist samples (r1p, r2) and live r3: z = (t_hist + t_live)/sqrt2, using the better-powered hist (r2)
    P = R.pivot(index="fix", columns="sample", values="t")
    P["z_r2_r3"] = (P.r2 + P.r3) / np.sqrt(2)
    P["z_all3"] = (P.r1p + P.r2 + P.r3) / np.sqrt(3)
    print("\n", P.round(2).to_string())
