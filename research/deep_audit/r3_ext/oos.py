"""Out-of-sample check of the round-3 survivors on the new re-clear days (2026-04-26..), which none of the R2V/N agents saw.
Baseline = live Q60 book (rs.ladder, cap 60, WEAK_S 13). Paired daily Δ, K_self 0.0195, crowd scaling γ 0 / 0.31.
Run: .venv/bin/python -I research/deep_audit/r3_ext/oos.py
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "r3_N3"))
from common import load_data, reclear_book, pnl_hourly, hac_t, rs, LO, HI  # noqa: E402

K0 = 0.0195
recs, H, _ = load_data()
s = H["s_final"].to_numpy()
lag1 = H["lag1"].to_numpy()
wk = H["is_wknd"].to_numpy()
cdm1 = H["crowd_dm1"].to_numpy()
agree = np.isfinite(cdm1) & (np.sign(cdm1) == np.sign(s)) & (cdm1 != 0)
disagree = np.isfinite(cdm1) & (np.sign(cdm1) != np.sign(s)) & (cdm1 != 0)
eve = H["hour"].isin(range(19, 24)).to_numpy()


def lad(sv, cap):
    return rs.ladder(sv, 0, cap, 10, LO, HI)


def ladder_fn(svec, capf, skip=None):
    def f(j, r):
        if skip is not None and skip[j]:
            return []
        sv = float(svec[j])
        if not np.isfinite(sv) or sv == 0:
            return []
        return rs.ladder(sv, float(r["d"]), float(capf(j)), 10, LO, HI)
    return f


def beta_fn(beta, cap):
    def f(j, r):
        sv = float(s[j])
        if not np.isfinite(sv) or sv == 0:
            return []
        q = min(cap, beta * abs(sv) / (2 * K0))
        off = rs.WEAK_OFF if abs(sv) < 13.0 else rs.OFF
        return rs._tranches(sv, r["d"], q * 0.5, 5, LO, HI, off) + rs._tranches(sv, r["d"], q * 0.5, 5, LO, HI, 0.0)
    return f


V = {
    "BASE Q60": ladder_fn(s, lambda j: 60.0),
    "full cap 180": ladder_fn(s, lambda j: 180.0),
    "β=0.10 cap 180": beta_fn(0.10, 180.0),
    "wknd lag1 HALF (Q60)": ladder_fn(np.where(wk, s - 0.5 * lag1, s), lambda j: 60.0),
    "wknd lag1 OFF (Q60)": ladder_fn(np.where(wk, s - lag1, s), lambda j: 60.0),
    "b3_s + cut 19-23 (Q60)": ladder_fn(np.where(agree, 0.5 * s, s), lambda j: 60.0, skip=eve),
    "cut 19-23 (Q60)": ladder_fn(s, lambda j: 60.0, skip=eve),
    "4A3 Q120 dis/Q40 agr + cut": ladder_fn(s, lambda j: 120.0 if disagree[j] else 40.0, skip=eve),
}
rs.WEAK_S = 13.0
R = {k: reclear_book(recs, f) for k, f in V.items()}
SPLIT = pd.Timestamp("2026-04-26", tz="UTC")
BL = [("May-Jun", "2026-04-26", "2026-07-01"), ("Jul-Aug", "2026-07-01", "2026-09-01")]
out = []
for g in (0.0, 0.31):
    base = pnl_hourly(H, *R["BASE Q60"], k=K0, gamma=g)
    bd = pd.Series(base, index=H.index).groupby(H.index.floor("D")).sum()
    out.append(f"\n## crowd γ={g} | BASE Q60 €/d: R2-old {bd[bd.index < SPLIT].mean():+,.0f} | NEW {bd[bd.index >= SPLIT].mean():+,.0f} (n {int((bd.index >= SPLIT).sum())} d)")
    out.append("| variant | OLD mean €/d | OLD t | NEW mean €/d | NEW t | NEW ex5 €k | May-Jun | Jul-Aug | NEW days Δ>0 |")
    out.append("|---|---|---|---|---|---|---|---|---|")
    for k in V:
        if k == "BASE Q60":
            continue
        dh = pd.Series(pnl_hourly(H, *R[k], k=K0, gamma=g) - base, index=H.index)
        d = dh.groupby(dh.index.floor("D")).sum()
        o, n = d[d.index < SPLIT], d[d.index >= SPLIT]
        bl = [n[(n.index >= pd.Timestamp(a, tz="UTC")) & (n.index < pd.Timestamp(b, tz="UTC"))].mean() for _, a, b in BL]
        ex5 = n.drop(n.nlargest(5).index).sum() / 1e3
        out.append(f"| {k} | {o.mean():+,.0f} | {hac_t(o.to_numpy()):+.2f} | {n.mean():+,.0f} | {hac_t(n.to_numpy()):+.2f} | {ex5:+,.0f} | "
                   f"{bl[0]:+,.0f} | {bl[1]:+,.0f} | {(n > 0).mean():.2f} |")
txt = "\n".join(out)
print(txt)
(Path(__file__).resolve().parent / "oos_out.md").write_text(txt + "\n")
