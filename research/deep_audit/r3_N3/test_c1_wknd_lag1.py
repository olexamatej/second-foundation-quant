"""Candidate 1: Weekend lag1 handling on weekend wind days (R2 re-clear).

Tests lag1 off, lag1 flipped, and lag1 halved on weekend wind days (and Sat/all-weekend controls).
All wind thresholds are ex-ante pre-R2 (2025-01-01..2025-07-30) quantiles.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from common import (
    GAMMAS,
    KS,
    daily_stats,
    fmt_row,
    load_data,
    pnl_hourly,
    reclear_book,
    standard_book_fn,
)

recs, H, qm = load_data()
s_base = H["s_final"].to_numpy()
lag1 = H["lag1"].to_numpy()

# Define gate-legal masks
masks = {
    "wknd_wind_p33": (H["is_wknd"] & (H["wind_fc_day"] >= qm["wind_fc_p33"])).to_numpy(),
    "wknd_wind_p50": (H["is_wknd"] & (H["wind_fc_day"] >= qm["wind_fc_p50"])).to_numpy(),
    "wknd_wind_p67": (H["is_wknd"] & (H["wind_fc_day"] >= qm["wind_fc_p67"])).to_numpy(),
    "wknd_wshare_p50": (H["is_wknd"] & (H["wind_share_day"] >= qm["wind_share_p50"])).to_numpy(),
    "wknd_all": H["is_wknd"].to_numpy(),
    "sat_all": H["is_sat"].to_numpy(),
    "sat_wind_p50": (H["is_sat"] & (H["wind_fc_day"] >= qm["wind_fc_p50"])).to_numpy(),
    "ctrl_all_days": np.ones(len(H), dtype=bool),
}

print("=== Mask coverage (days in R2, 253 total) ===")
for nm, m in masks.items():
    d_cnt = H.loc[m, "day"].nunique()
    print(f"  {nm:18s}: {d_cnt:3d} days ({d_cnt/253*100:4.1f}%)")

# Diagnostic: correlation/alignment of lag1 vs realised spread on weekend wind days by block
print("\n=== Diagnostic: lag1 vs realised spread (EUR/MWh) on wknd_wind_p33 vs weekday ===")
for lbl, m in [("weekday", (~H["is_wknd"]).to_numpy()), ("wknd_all", masks["wknd_all"]),
               ("sat_all", masks["sat_all"]), ("wknd_wind_p33", masks["wknd_wind_p33"]),
               ("wknd_wind_p50", masks["wknd_wind_p50"])]:
    sub = H[m]
    corr = np.corrcoef(sub["lag1"], sub["spread"])[0, 1]
    hit = (np.sign(sub["lag1"]) == np.sign(sub["spread"])).mean()
    # By block
    blks = []
    for bnm, a, b in [("AO", "2025-07-31", "2025-11-01"), ("NJ", "2025-11-01", "2026-02-01"), ("FA", "2026-02-01", "2026-05-01")]:
        sb = sub[(sub.index >= pd.Timestamp(a, tz="UTC")) & (sub.index < pd.Timestamp(b, tz="UTC"))]
        c_b = np.corrcoef(sb["lag1"], sb["spread"])[0, 1] if len(sb) > 5 else np.nan
        h_b = (np.sign(sb["lag1"]) == np.sign(sb["spread"])).mean() if len(sb) > 0 else np.nan
        blks.append(f"{bnm}:r={c_b:+.2f}/hit={h_b:.2f}")
    print(f"  {lbl:15s}: n_d={sub.day.nunique():3d}, mean_lag1={sub.lag1.mean():+.2f}, mean_sp={sub.spread.mean():+.2f}, "
          f"r={corr:+.2f}, hit={hit:.2f} | " + " ".join(blks))

# Build variants
variants = []
for mname in ["wknd_wind_p33", "wknd_wind_p50", "wknd_wind_p67", "wknd_wshare_p50", "wknd_all", "sat_all", "sat_wind_p50"]:
    m = masks[mname]
    variants.append((f"{mname}: lag1 OFF", np.where(m, s_base - lag1, s_base)))
    variants.append((f"{mname}: lag1 FLIP", np.where(m, s_base - 2.0 * lag1, s_base)))
for mname in ["wknd_wind_p33", "wknd_all", "sat_all"]:
    m = masks[mname]
    variants.append((f"{mname}: lag1 HALF", np.where(m, s_base - 0.5 * lag1, s_base)))
variants.append(("ctrl_all_days: lag1 OFF", s_base - lag1))

print(f"\nTotal Candidate 1 variants: {len(variants)}")

# Re-clear baselines and variants at QMAX=60 (LIVE) and QMAX=180 (uncapped reference)
for cap in (60.0, 180.0):
    n_b, pb_b = reclear_book(recs, standard_book_fn(s_base, cap))
    p_b = {k: pd.Series(pnl_hourly(H, n_b, pb_b, k=k, gamma=0.0), index=H.index) for k in KS}
    p_b_g = {gn: pd.Series(pnl_hourly(H, n_b, pb_b, k=0.0195, gamma=g), index=H.index) for gn, g in GAMMAS.items()}

    print(f"\n=== CAP = {cap:g} MW (Δ vs baseline at cap={cap:g}, K=0.0195, γ=0) ===")
    print("| variant | Δ €/d | NW t | total | ex-top-5 | pos (on Δ≠0) | Aug-Oct / Nov-Jan / Feb-Apr | same | t(K.0087/.028) | g.31 €/d (t) | g.42 €/d (t) |")
    print("|---|---:|---:|---:|---:|---|---:|---:|---|---:|---:|")
    rows = []
    for name, s_v in variants:
        n_v, pb_v = reclear_book(recs, standard_book_fn(s_v, cap))
        dh = pd.Series(pnl_hourly(H, n_v, pb_v, k=0.0195, gamma=0.0), index=H.index) - p_b[0.0195]
        st = daily_stats(dh)
        t_lo = daily_stats(pd.Series(pnl_hourly(H, n_v, pb_v, k=0.0087, gamma=0.0), index=H.index) - p_b[0.0087])["t"]
        t_hi = daily_stats(pd.Series(pnl_hourly(H, n_v, pb_v, k=0.028, gamma=0.0), index=H.index) - p_b[0.028])["t"]
        st_g31 = daily_stats(pd.Series(pnl_hourly(H, n_v, pb_v, k=0.0195, gamma=0.31), index=H.index) - p_b_g["x2 (g.31)"])
        st_g42 = daily_stats(pd.Series(pnl_hourly(H, n_v, pb_v, k=0.0195, gamma=0.42), index=H.index) - p_b_g["x3 (g.42)"])
        print(
            fmt_row(name, st)
            + f" {t_lo:+.2f}/{t_hi:+.2f} | {st_g31['mean']:+,.0f} ({st_g31['t']:+.2f}) | {st_g42['mean']:+,.0f} ({st_g42['t']:+.2f}) |"
        )
        rows.append(dict(cap=cap, name=name, **st, t_k0087=t_lo, t_k028=t_hi,
                         g31_mean=st_g31["mean"], g31_t=st_g31["t"],
                         g42_mean=st_g42["mean"], g42_t=st_g42["t"]))
    pd.DataFrame(rows).to_csv(f"/tmp/r3_N3/c1_cap{int(cap)}.csv", index=False)
