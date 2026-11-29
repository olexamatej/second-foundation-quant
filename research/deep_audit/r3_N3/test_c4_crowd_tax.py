"""Candidate 4: Own ideas targeting the crowd tax at 180 MW (R2 re-clear).

Two tightly pre-registered families (8 variants total), evaluated vs LIVE QMAX=60 baseline
across crowd worlds x1 (g=0), x2 (g=0.31), x3 (g=0.42), x3_lin (g=0.62), plus 60 MW cap check:
  Family 4A — Crowd-Gated Cap Lift: keep crowded hours (sign(crowd_dm1)==sign(s)) at Q=30..60,
              lift cap to Q=120..180 only on uncrowded/disagree hours (and optionally 06-18 UTC).
  Family 4B — Edge-Floor Sizing (deadband): q = min(cap, max(0, |s| - T) / (2 * K_eff)),
              shedding low-|s| hours where crowd impact eats the small edge while deploying
              up to 180 MW on high-conviction hours.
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
disagree = np.isfinite(crowd_dm1) & (np.sign(crowd_dm1) != np.sign(s_base)) & (crowd_dm1 != 0)
eve_mask = H["hour"].isin(range(19, 24)).to_numpy()


def make_crowd_gated_cap_fn(q_agree: float, q_disagree: float, *, cut_eve: bool = False, min_s_lift: float = 0.0):
    def _fn(j, r):
        if cut_eve and eve_mask[j]:
            return []
        s = float(s_base[j])
        d = float(r["d"])
        if not np.isfinite(s) or s == 0.0:
            return []
        if disagree[j] and abs(s) >= min_s_lift:
            cap = q_disagree
        else:
            cap = q_agree
        return rs.ladder(s, d, cap, 10, LO, HI)

    return _fn


def make_edge_floor_fn(cap: float, thresh: float, k_eff: float, *, cut_eve: bool = False):
    """q = min(cap, max(0, |s| - thresh) / (2 * k_eff)), priced with standard rs tranches."""
    def _fn(j, r):
        if cut_eve and eve_mask[j]:
            return []
        s = float(s_base[j])
        d = float(r["d"])
        if not np.isfinite(s) or abs(s) <= thresh:
            return []
        q = min(cap, (abs(s) - thresh) / (2.0 * k_eff))
        if q < v2.MIN_TRANCHE_MW:
            return []
        n = 10
        na = min(n, max(1, round(n * rs.FRAC)))
        off = rs.WEAK_OFF if abs(s) < rs.WEAK_S else rs.OFF
        out = rs._tranches(s, d, q * rs.FRAC, na, LO, HI, off)
        if na < n and rs.FRAC < 1.0:
            out += rs._tranches(s, d, q * (1.0 - rs.FRAC), n - na, LO, HI, 0.0)
        return out

    return _fn


# Baseline: LIVE QMAX=60
n_b60, pb_b60 = reclear_book(recs, standard_book_fn(s_base, 60.0))
p_b60 = {k: pd.Series(pnl_hourly(H, n_b60, pb_b60, k=k, gamma=0.0), index=H.index) for k in KS}
p_b60_g = {gn: pd.Series(pnl_hourly(H, n_b60, pb_b60, k=0.0195, gamma=g), index=H.index) for gn, g in GAMMAS.items()}

variants_180 = [
    # 4A: Crowd-gated cap lift (180 MW cap)
    ("4A1: Q120 disagree / Q60 agree", make_crowd_gated_cap_fn(60.0, 120.0)),
    ("4A2: Q180 disagree / Q60 agree", make_crowd_gated_cap_fn(60.0, 180.0)),
    ("4A3: Q120 disagree / Q40 agree + cut 19-23", make_crowd_gated_cap_fn(40.0, 120.0, cut_eve=True)),
    ("4A4: Q180 disagree (|s|>=13) / Q60 agree", make_crowd_gated_cap_fn(60.0, 180.0, min_s_lift=13.0)),
    # 4B: Edge-floor sizing (180 MW cap)
    ("4B1: floor T=8, Keff=0.08, cap 180", make_edge_floor_fn(180.0, 8.0, 0.08)),
    ("4B2: floor T=10, Keff=0.08, cap 180", make_edge_floor_fn(180.0, 10.0, 0.08)),
    ("4B3: floor T=8, Keff=0.10, cap 180 + cut 19-23", make_edge_floor_fn(180.0, 8.0, 0.10, cut_eve=True)),
    ("4B4: floor T=13, Keff=0.05, cap 180", make_edge_floor_fn(180.0, 13.0, 0.05)),
]

# 60 MW cap versions of the same ideas (cannot lift above 60, only shed crowded/weak hours)
variants_60 = [
    ("4A_60: Q60 disagree / Q40 agree", make_crowd_gated_cap_fn(40.0, 60.0)),
    ("4B_60: floor T=8, Keff=0.08, cap 60", make_edge_floor_fn(60.0, 8.0, 0.08)),
]

print(f"Total Candidate 4 variants: {len(variants_180)} (180 MW cap) + {len(variants_60)} (60 MW cap)")

rows = []
for lbl, vlist in [("180 MW CAP (vs LIVE QMAX=60 BASELINE)", variants_180),
                   ("60 MW CAP (vs LIVE QMAX=60 BASELINE)", variants_60)]:
    print(f"\n=== {lbl} (K=0.0195) ===")
    print("| variant | Δ €/d | NW t | total | ex-top-5 | pos (on Δ≠0) | Aug-Oct / Nov-Jan / Feb-Apr | same | t(K.0087/.028) | g.31 €/d (t) | g.42 €/d (t) | g.62 €/d (t) | mean |MW| |")
    print("|---|---:|---:|---:|---:|---|---:|---:|---|---:|---:|---:|---:|")
    for name, fn in vlist:
        n_v, pb_v = reclear_book(recs, fn)
        dh = pd.Series(pnl_hourly(H, n_v, pb_v, k=0.0195, gamma=0.0), index=H.index) - p_b60[0.0195]
        st = daily_stats(dh)
        t_lo = daily_stats(pd.Series(pnl_hourly(H, n_v, pb_v, k=0.0087, gamma=0.0), index=H.index) - p_b60[0.0087])["t"]
        t_hi = daily_stats(pd.Series(pnl_hourly(H, n_v, pb_v, k=0.028, gamma=0.0), index=H.index) - p_b60[0.028])["t"]
        st_g31 = daily_stats(pd.Series(pnl_hourly(H, n_v, pb_v, k=0.0195, gamma=0.31), index=H.index) - p_b60_g["x2 (g.31)"])
        st_g42 = daily_stats(pd.Series(pnl_hourly(H, n_v, pb_v, k=0.0195, gamma=0.42), index=H.index) - p_b60_g["x3 (g.42)"])
        st_g62 = daily_stats(pd.Series(pnl_hourly(H, n_v, pb_v, k=0.0195, gamma=0.62), index=H.index) - p_b60_g["x3lin (g.62)"])
        mean_mw = float(np.abs(n_v).mean())
        print(
            fmt_row(name, st)
            + f" {t_lo:+.2f}/{t_hi:+.2f} | {st_g31['mean']:+,.0f} ({st_g31['t']:+.2f}) | "
            + f"{st_g42['mean']:+,.0f} ({st_g42['t']:+.2f}) | {st_g62['mean']:+,.0f} ({st_g62['t']:+.2f}) | {mean_mw:.1f} |"
        )
        rows.append(dict(group=lbl, name=name, **st, t_k0087=t_lo, t_k028=t_hi,
                         g31_mean=st_g31["mean"], g31_t=st_g31["t"],
                         g42_mean=st_g42["mean"], g42_t=st_g42["t"],
                         g62_mean=st_g62["mean"], g62_t=st_g62["t"], mean_mw=mean_mw))

print(f"\nBaseline LIVE QMAX=60 mean |MW|: {np.abs(n_b60).mean():.1f}")
pd.DataFrame(rows).to_csv("/tmp/r3_N3/c4_crowd_tax.csv", index=False)
