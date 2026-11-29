"""Candidate 3: b3 (half size when lag-1 crowd agrees) + evening 19-23 UTC cut (R2 re-clear).

Tests both R2V5's exact b3 (s -> s/2) and literal half-size b3 (q -> q/2), standalone and
combined with dropping hours 19-23 UTC, at LIVE config (QMAX=60) and uncapped 180 MW.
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
crowd_dm1 = H["crowd_dm1"].to_numpy()
agree = np.isfinite(crowd_dm1) & (np.sign(crowd_dm1) == np.sign(s_base)) & (crowd_dm1 != 0)
eve_mask = H["hour"].isin(range(19, 24)).to_numpy()
keep_no_eve = ~eve_mask

print(f"b3 agree share: {agree.mean():.3f} ({agree.sum()}/{len(H)} h); evening 19-23 share: {eve_mask.mean():.3f}")


def make_b3_fn(cap: float, *, cut_eve: bool = False, mode: str = "none"):
    """mode: 'none', 's_half' (R2V5), 'q_half' (literal half size), 'sq_half' (both)."""
    def _fn(j, r):
        if cut_eve and eve_mask[j]:
            return []
        s = float(s_base[j])
        d = float(r["d"])
        if not np.isfinite(s) or s == 0.0:
            return []
        ag = bool(agree[j])
        if mode == "s_half" and ag:
            return rs.ladder(s * 0.5, d, cap, 10, LO, HI)
        if mode == "q_half" and ag:
            q = min(cap, abs(s) / (2.0 * v2.K_REAL)) * 0.5
            n = 10
            na = min(n, max(1, round(n * rs.FRAC)))
            off = rs.WEAK_OFF if abs(s) < rs.WEAK_S else rs.OFF
            out = rs._tranches(s, d, q * rs.FRAC, na, LO, HI, off)
            if na < n and rs.FRAC < 1.0:
                out += rs._tranches(s, d, q * (1.0 - rs.FRAC), n - na, LO, HI, 0.0)
            return out
        if mode == "sq_half" and ag:
            return rs.ladder(s * 0.5, d, cap * 0.5, 10, LO, HI)
        return rs.ladder(s, d, cap, 10, LO, HI)

    return _fn


specs = [
    ("cut 19-23 alone", True, "none"),
    ("b3_s (R2V5: s/2 on agree) alone", False, "s_half"),
    ("b3_q (literal q/2 on agree) alone", False, "q_half"),
    ("b3_s + cut 19-23", True, "s_half"),
    ("b3_q + cut 19-23", True, "q_half"),
    ("b3_sq (s/2 & cap/2) + cut 19-23", True, "sq_half"),
]
print(f"Total Candidate 3 variants (per cap): {len(specs)}")

rows = []
# Baseline at QMAX=60 (LIVE) and QMAX=180
n_b60, pb_b60 = reclear_book(recs, standard_book_fn(s_base, 60.0))
p_b60 = {k: pd.Series(pnl_hourly(H, n_b60, pb_b60, k=k, gamma=0.0), index=H.index) for k in KS}
p_b60_g = {gn: pd.Series(pnl_hourly(H, n_b60, pb_b60, k=0.0195, gamma=g), index=H.index) for gn, g in GAMMAS.items()}

for cap in (60.0, 180.0):
    n_b, pb_b = (n_b60, pb_b60) if cap == 60.0 else reclear_book(recs, standard_book_fn(s_base, 180.0))
    p_b = {k: pd.Series(pnl_hourly(H, n_b, pb_b, k=k, gamma=0.0), index=H.index) for k in KS}
    p_b_g = {gn: pd.Series(pnl_hourly(H, n_b, pb_b, k=0.0195, gamma=g), index=H.index) for gn, g in GAMMAS.items()}

    print(f"\n=== CAP = {cap:g} MW (Δ vs baseline at cap={cap:g}, K=0.0195, γ=0) ===")
    print("| variant | Δ €/d | NW t | total | ex-top-5 | pos (on Δ≠0) | Aug-Oct / Nov-Jan / Feb-Apr | same | t(K.0087/.028) | g.31 €/d (t) | g.42 €/d (t) |")
    print("|---|---:|---:|---:|---:|---|---:|---:|---|---:|---:|")
    for name, cut_eve, mode in specs:
        n_v, pb_v = reclear_book(recs, make_b3_fn(cap, cut_eve=cut_eve, mode=mode))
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
        rows.append(dict(cap=cap, vs=f"Q{int(cap)}", name=name, **st, t_k0087=t_lo, t_k028=t_hi,
                         g31_mean=st_g31["mean"], g31_t=st_g31["t"], g42_mean=st_g42["mean"], g42_t=st_g42["t"]))

        # If cap == 180, also compare directly vs LIVE QMAX=60 baseline!
        if cap == 180.0:
            dh60 = pd.Series(pnl_hourly(H, n_v, pb_v, k=0.0195, gamma=0.0), index=H.index) - p_b60[0.0195]
            st60 = daily_stats(dh60)
            st60_g31 = daily_stats(pd.Series(pnl_hourly(H, n_v, pb_v, k=0.0195, gamma=0.31), index=H.index) - p_b60_g["x2 (g.31)"])
            st60_g42 = daily_stats(pd.Series(pnl_hourly(H, n_v, pb_v, k=0.0195, gamma=0.42), index=H.index) - p_b60_g["x3 (g.42)"])
            rows.append(dict(cap=180.0, vs="Q60_LIVE", name=name, **st60, t_k0087=np.nan, t_k028=np.nan,
                             g31_mean=st60_g31["mean"], g31_t=st60_g31["t"], g42_mean=st60_g42["mean"], g42_t=st60_g42["t"]))

print("\n=== CAP = 180 MW VARIANTS DIRECTLY VS LIVE QMAX=60 BASELINE (K=0.0195) ===")
print("| variant (at cap 180 vs LIVE Q60) | Δ €/d | NW t | total | ex-top-5 | pos (on Δ≠0) | Aug-Oct / Nov-Jan / Feb-Apr | same | g.31 €/d (t) | g.42 €/d (t) |")
print("|---|---:|---:|---:|---:|---|---:|---:|---:|---:|")
for r in rows:
    if r["vs"] == "Q60_LIVE":
        print(fmt_row(r["name"], r) + f" {r['g31_mean']:+,.0f} ({r['g31_t']:+.2f}) | {r['g42_mean']:+,.0f} ({r['g42_t']:+.2f}) |")

pd.DataFrame(rows).to_csv("/tmp/r3_N3/c3_b3_eve.csv", index=False)
