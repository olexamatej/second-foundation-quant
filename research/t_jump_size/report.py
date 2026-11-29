"""Stats for reclear_jump.parquet: Δ vs J80 per era, risk view.  .venv/bin/python -I research/t_jump_size/report.py [file]"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

R = pd.read_parquet(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).parent / "reclear_jump.parquet")
NAMES = ["J80", "J100", "J120", "CONVEX", "AGREE"]
ERAS = [("R2 60MW (v2rs, mkt Δ)", lambda x: (x.day < "2026-11-23")),
        ("R3 180 v2rs (mkt Δ)", lambda x: (x.day >= "2026-11-23") & (x.era == "M")),
        ("R3 180 unified (exact)", lambda x: (x.era == "U"))]


def daily(x, n, k):
    q, cp = x[n + "|q"], x[n + "|cp"]
    return (q * (x.rt - k * (q - x.q_own) - cp)).groupby(x.day).sum()


def tt(v):
    return v.mean() / v.std(ddof=1) * np.sqrt(len(v)) if len(v) > 2 and v.std() > 0 else np.nan


def dd(v):
    c = v.cumsum(); return (c - c.cummax()).min()


for k in (0.0195, 0.03):
    print(f"\n================ k = {k}")
    ts = {n: [] for n in NAMES[1:]}
    for el, m in ERAS:
        x = R[m(R)]
        b = daily(x, "J80", k)
        print(f"--- {el}: n {len(b)} days {b.index.min()}..{b.index.max()} | J80 mean {b.mean():+,.0f} worst {b.min():+,.0f} "
              f"DD {dd(b)/1e3:+.0f}k P(<-150k) {(b < -150e3).mean():.3f}")
        for n in NAMES[1:]:
            v = daily(x, n, k); dv = v - b
            mo = dv.groupby(dv.index.str[:7]).sum(); l60 = dv.iloc[-60:]
            ts[n].append(tt(dv))
            cvar_b = b.sort_values().iloc[:max(1, len(b) // 20)].mean(); cvar_v = v.sort_values().iloc[:max(1, len(v) // 20)].mean()
            print(f"  {n:7s} Δ {dv.mean():+7,.0f}/d t{tt(dv):+5.2f} ex5 {dv.sort_values().iloc[:-5].mean():+6,.0f} "
                  f"new60 {l60.mean():+6,.0f}(t{tt(l60):+4.1f}) mo {int((mo > 0).sum())}+/{int((mo <= 0).sum())}- | "
                  f"worst {v.min()/1e3:+5.0f}k (J80 {b.min()/1e3:+.0f}k) DD {dd(v)/1e3:+5.0f}k (J80 {dd(b)/1e3:+.0f}k) "
                  f"CVaR5 {cvar_v/1e3:+.0f}k ({cvar_b/1e3:+.0f}k) P<-150k {(v < -150e3).mean():.3f} "
                  f"sd {v.std()/1e3:.0f}k ({b.std()/1e3:.0f}k) Δsd {dv.std()/1e3:.1f}k worstΔ {dv.min()/1e3:+.0f}k")
    print("  combined z (Stouffer over 3 eras): " + ", ".join(f"{n} {np.nansum(t)/np.sqrt(np.isfinite(t).sum()):+.2f}" for n, t in ts.items()))

# Risk-adjusted: certainty-equivalent mean - lam*var/2 for 180 MW days (both R3 parts), lam per 1M EUR of risk tolerance
print("\n=== risk view, all R3 180 MW days, k 0.0195: CE = mean - var/(2*T) for risk tolerance T")
x = R[R.day >= "2026-11-23"]; b = daily(x, "J80", 0.0195)
for T in (1e6, 3e5, 1e5):
    print(f"  T={T/1e3:.0f}k: " + " ".join(f"{n} {(daily(x, n, 0.0195).mean() - daily(x, n, 0.0195).var() / (2 * T)):+,.0f}" for n in NAMES))
