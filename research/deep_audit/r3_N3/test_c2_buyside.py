"""Candidate 2: Buy-side full-fill and asymmetric buy sizing (R2 re-clear).

Tests R4's claim (+222k..+252k, t=1.33..1.50 RELAY) on R2 live-curve re-clear.
Baseline is LIVE config: QMAX=60 MW (H13, 06-23 UTC). Also reports QMAX=180 reference and
crowd-scaling sensitivity (gamma = 0.31, 0.42).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from common import (
    GAMMAS,
    HI,
    KS,
    LO,
    daily_stats,
    fmt_row,
    load_data,
    pnl_hourly,
    reclear_book,
    rs,
    standard_book_fn,
    v2,
)

recs, H, _ = load_data()
s_base = H["s_final"].to_numpy()


def make_ladder_fn(
    cap_buy: float,
    cap_sell: float,
    *,
    buy_marketable: bool = False,
    sell_marketable: bool = False,
    buy_mkt_min_s: float = 0.0,
    buy_off: float | None = None,
    buy_frac: float | None = None,
    buy_q_mult: float = 1.0,
    sell_q_mult: float = 1.0,
):
    def _fn(j, r):
        s = float(s_base[j])
        d = float(r["d"])
        if not np.isfinite(s) or s == 0.0:
            return []
        is_buy = s > 0
        cap = cap_buy if is_buy else cap_sell
        q_mult = buy_q_mult if is_buy else sell_q_mult
        q = min(cap, abs(s) / (2.0 * v2.K_REAL) * q_mult)
        if q <= 0:
            return []
        if is_buy and buy_marketable and abs(s) >= buy_mkt_min_s:
            return [("buy", 1200.0, round(float(q), 3))]
        if (not is_buy) and sell_marketable:
            return [("sell", LO, round(float(q), 3))]
        if is_buy and (buy_off is not None or buy_frac is not None):
            frac = rs.FRAC if buy_frac is None else buy_frac
            off = (rs.WEAK_OFF if abs(s) < rs.WEAK_S else rs.OFF) if buy_off is None else buy_off
            n = 10
            na = min(n, max(1, round(n * frac)))
            out = rs._tranches(s, d, q * frac, na, LO, HI, off)
            if na < n and frac < 1.0:
                out += rs._tranches(s, d, q * (1.0 - frac), n - na, LO, HI, 0.0)
            return out
        # Standard rs.ladder with possibly scaled q
        if q_mult == 1.0:
            return rs.ladder(s, d, cap, 10, LO, HI)
        n = 10
        na = min(n, max(1, round(n * rs.FRAC)))
        off = rs.WEAK_OFF if abs(s) < rs.WEAK_S else rs.OFF
        out = rs._tranches(s, d, q * rs.FRAC, na, LO, HI, off)
        if na < n and rs.FRAC < 1.0:
            out += rs._tranches(s, d, q * (1.0 - rs.FRAC), n - na, LO, HI, 0.0)
        return out

    return _fn


# Diagnostics on buy vs sell fill rates in LIVE QMAX=60 baseline
n_b60, pb_b60 = reclear_book(recs, standard_book_fn(s_base, 60.0))
q_req60 = np.minimum(60.0, np.abs(s_base) / (2.0 * v2.K_REAL))
is_buy = s_base > 0
fill_rate = np.abs(n_b60) / np.maximum(q_req60, 1e-9)
print("=== Diagnostic: LIVE QMAX=60 baseline fill rates & edge (EUR/MWh) ===")
for lbl, m in [("BUY (s>0)", is_buy), ("SELL (s<0)", ~is_buy)]:
    fr = fill_rate[m]
    sp = H["spread"].to_numpy()[m]
    sgn_sp = np.where(is_buy[m], sp, -sp)
    da_minus_d = (H["da"] - H["d"]).to_numpy()[m]
    unfilled = fr < 0.99
    print(f"  {lbl:10s}: n_h={m.sum():4d}, mean_fill={fr.mean():.3f}, full_fill_pct={(fr>=0.99).mean():.3f}, "
          f"mean(DA-d)={np.nanmean(da_minus_d):+.1f} | edge(filled)={sgn_sp[~unfilled].mean():+.2f}, "
          f"edge(part/unfill)={sgn_sp[unfilled].mean():+.2f}")

# 1) Variants under LIVE QMAX=60 (both 60 MW cap and 180 MW cap with QMAX=60 baseline)
variants_live = [
    ("buy full-fill (mkt 1200) @Q60", make_ladder_fn(60, 60, buy_marketable=True)),
    ("buy full-fill |s|>=13 @Q60", make_ladder_fn(60, 60, buy_marketable=True, buy_mkt_min_s=13.0)),
    ("buy OFF=40 (frac 0.5) @Q60", make_ladder_fn(60, 60, buy_off=40.0, buy_frac=0.5)),
    ("buy FRAC=1.0 (all +20/10) @Q60", make_ladder_fn(60, 60, buy_frac=1.0)),
    ("buy FRAC=0.75 (+20/10) @Q60", make_ladder_fn(60, 60, buy_frac=0.75)),
    ("ctrl: sell full-fill @Q60", make_ladder_fn(60, 60, sell_marketable=True)),
    ("ctrl: both full-fill @Q60", make_ladder_fn(60, 60, buy_marketable=True, sell_marketable=True)),
    ("asym size: buy q*1.25 (cap 60)", make_ladder_fn(60, 60, buy_q_mult=1.25)),
    ("asym size: sell cap 40 / buy 60", make_ladder_fn(60, 40)),
    # 180 MW cap-specific asymmetric sizing (compared vs LIVE QMAX=60 baseline!)
    ("180-cap asym: buy Q90 / sell Q60", make_ladder_fn(90, 60)),
    ("180-cap asym: buy Q120 / sell Q60", make_ladder_fn(120, 60)),
    ("180-cap asym: buy Q90 mkt / sell Q60", make_ladder_fn(90, 60, buy_marketable=True)),
]

print(f"\nTotal Candidate 2 variants (vs LIVE QMAX=60 baseline): {len(variants_live)}")
p_b60 = {k: pd.Series(pnl_hourly(H, n_b60, pb_b60, k=k, gamma=0.0), index=H.index) for k in KS}
p_b60_g = {gn: pd.Series(pnl_hourly(H, n_b60, pb_b60, k=0.0195, gamma=g), index=H.index) for gn, g in GAMMAS.items()}

print("\n=== VS LIVE QMAX=60 BASELINE (K=0.0195, γ=0; plus crowd x2/x3 sensitivity) ===")
print("| variant | Δ €/d | NW t | total | ex-top-5 | pos (on Δ≠0) | Aug-Oct / Nov-Jan / Feb-Apr | same | t(K.0087/.028) | g.31 €/d (t) | g.42 €/d (t) |")
print("|---|---:|---:|---:|---:|---|---:|---:|---|---:|---:|")
rows = []
for name, fn in variants_live:
    n_v, pb_v = reclear_book(recs, fn)
    dh = pd.Series(pnl_hourly(H, n_v, pb_v, k=0.0195, gamma=0.0), index=H.index) - p_b60[0.0195]
    st = daily_stats(dh)
    t_lo = daily_stats(pd.Series(pnl_hourly(H, n_v, pb_v, k=0.0087, gamma=0.0), index=H.index) - p_b60[0.0087])["t"]
    t_hi = daily_stats(pd.Series(pnl_hourly(H, n_v, pb_v, k=0.028, gamma=0.0), index=H.index) - p_b60[0.028])["t"]
    st_g31 = daily_stats(pd.Series(pnl_hourly(H, n_v, pb_v, k=0.0195, gamma=0.31), index=H.index) - p_b60_g["x2 (g.31)"])
    st_g42 = daily_stats(pd.Series(pnl_hourly(H, n_v, pb_v, k=0.0195, gamma=0.42), index=H.index) - p_b60_g["x3 (g.42)"])
    print(
        fmt_row(name, st)
        + f" {t_lo:+.2f}/{t_hi:+.2f} | {st_g31['mean']:+,.0f} ({st_g31['t']:+.2f}) | {st_g42['mean']:+,.0f} ({st_g42['t']:+.2f}) |"
    )
    rows.append(dict(base="Q60", name=name, **st, t_k0087=t_lo, t_k028=t_hi,
                     g31_mean=st_g31["mean"], g31_t=st_g31["t"], g42_mean=st_g42["mean"], g42_t=st_g42["t"]))

# 2) Also check buy full-fill at uncapped 180 MW vs 180 MW baseline
n_b180, pb_b180 = reclear_book(recs, standard_book_fn(s_base, 180.0))
p_b180 = {k: pd.Series(pnl_hourly(H, n_b180, pb_b180, k=k, gamma=0.0), index=H.index) for k in KS}
p_b180_g = {gn: pd.Series(pnl_hourly(H, n_b180, pb_b180, k=0.0195, gamma=g), index=H.index) for gn, g in GAMMAS.items()}
print("\n=== REFERENCE: UNCAPPED QMAX=180 (Δ vs QMAX=180 baseline) ===")
print("| variant | Δ €/d | NW t | total | ex-top-5 | pos (on Δ≠0) | Aug-Oct / Nov-Jan / Feb-Apr | same | t(K.0087/.028) | g.31 €/d (t) | g.42 €/d (t) |")
print("|---|---:|---:|---:|---:|---|---:|---:|---|---:|---:|")
for name, fn in [
    ("buy full-fill (mkt 1200) @Q180", make_ladder_fn(180, 180, buy_marketable=True)),
    ("buy FRAC=1.0 @Q180", make_ladder_fn(180, 180, buy_frac=1.0)),
    ("ctrl: sell full-fill @Q180", make_ladder_fn(180, 180, sell_marketable=True)),
]:
    n_v, pb_v = reclear_book(recs, fn)
    dh = pd.Series(pnl_hourly(H, n_v, pb_v, k=0.0195, gamma=0.0), index=H.index) - p_b180[0.0195]
    st = daily_stats(dh)
    t_lo = daily_stats(pd.Series(pnl_hourly(H, n_v, pb_v, k=0.0087, gamma=0.0), index=H.index) - p_b180[0.0087])["t"]
    t_hi = daily_stats(pd.Series(pnl_hourly(H, n_v, pb_v, k=0.028, gamma=0.0), index=H.index) - p_b180[0.028])["t"]
    st_g31 = daily_stats(pd.Series(pnl_hourly(H, n_v, pb_v, k=0.0195, gamma=0.31), index=H.index) - p_b180_g["x2 (g.31)"])
    st_g42 = daily_stats(pd.Series(pnl_hourly(H, n_v, pb_v, k=0.0195, gamma=0.42), index=H.index) - p_b180_g["x3 (g.42)"])
    print(
        fmt_row(name, st)
        + f" {t_lo:+.2f}/{t_hi:+.2f} | {st_g31['mean']:+,.0f} ({st_g31['t']:+.2f}) | {st_g42['mean']:+,.0f} ({st_g42['t']:+.2f}) |"
    )
    rows.append(dict(base="Q180", name=name, **st, t_k0087=t_lo, t_k028=t_hi,
                     g31_mean=st_g31["mean"], g31_t=st_g31["t"], g42_mean=st_g42["mean"], g42_t=st_g42["t"]))

pd.DataFrame(rows).to_csv("/tmp/r3_N3/c2_buyside.csv", index=False)
