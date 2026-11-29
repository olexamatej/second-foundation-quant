"""Forward-shadow report: per candidate, paired daily Δ vs the rebuilt live book over settled forward days.

Reads data/sf_shadow/settled.jsonl (run.py). Read-only, no API.  uv run python research/sf_shadow/report.py

Tier B (SF pass tiers, small tweaks), applied with t_live = the forward t written here:
  1. sign(t_hist) == sign(t_live)
  2. z = (t_hist + t_live)/√2 ≥ 2
  3. no catastrophic sub-window: no 7-day block (consecutive forward days) with mean Δ < −2000 €/day.
t_hist is frozen from the research READMEs (below). The forward t comes from the DA-curve re-clear at K 0.0195 when
there are curves for the day, else from the proxy. F20's proxy Δ is identically 0 (the proxy sees size, not limits),
so for F20 only the re-clear counts, and the proxy is an upper bound on its edge.
"""
import json
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parents[2]
SET = ROOT / "data/sf_shadow/settled.jsonl"
START = (ROOT / "data/sf_shadow/START").read_text().strip() if (ROOT / "data/sf_shadow/START").exists() else "?"
T_HIST = {  # frozen, from the research READMEs
    "C6": (0.38, "sf_conf_size README: C6 adapt28 hist engine Δ +9.2k, t 0.38"),
    "F20": (2.12, "sf_conf_size README: P1'' agg20 hist engine Δ +56.1k, t 2.12"),
    "E": (-0.31, "sf_search_level README: E_nlrw_w90_c10 hist engine Δ −34k, t −0.31"),
}
BLOCK, CATA = 7, -2000.0


def tstat(x):
    x = np.asarray(x, float)
    return float(x.mean() / (x.std(ddof=1) / np.sqrt(len(x)))) if len(x) > 2 and x.std(ddof=1) > 0 else float("nan")


def main():
    R = [json.loads(l) for l in SET.read_text().splitlines() if l.strip()] if SET.exists() else []
    print(f"forward shadow since START {START}: {len(R)} settled days"
          + (f" ({R[0]['day']}..{R[-1]['day']})" if R else ""))
    if not R:
        print("nothing settled yet"); return
    D = pd.DataFrame(index=[r["day"] for r in R])
    for c in ("live", "C6", "F20", "E"):
        D[f"px_{c}"] = [r["proxy"][c] for r in R]
        for K in ("0.0087", "0.0195", "0.028"):
            D[f"rc{K}_{c}"] = [r["reclear"].get(K, {}).get(c, np.nan) for r in R]
    D["actual"] = [r["live_actual"] for r in R]
    print(f"live book: proxy {D.px_live.mean():,.0f} €/d | re-clear K0.0195 {D['rc0.0195_live'].mean():,.0f} €/d"
          f" | bot actual (pnl.jsonl) {pd.to_numeric(D.actual).mean():,.0f} €/d"
          f" | corr(re-clear, actual) {D['rc0.0195_live'].corr(pd.to_numeric(D.actual)):.3f}")
    print()
    print(f"{'cand':5} {'n':>3} {'proxy Δ€/d':>10} {'t':>6} | {'re-clear Δ€/d K .0087/.0195/.028':>34} {'t(.0195)':>8} |"
          f" {'t_hist':>6} {'z':>5} {'worst7d':>8}  Tier B")
    for c in ("C6", "F20", "E"):
        dp = D[f"px_{c}"] - D.px_live
        rc = {K: D[f"rc{K}_{c}"] - D[f"rc{K}_live"] for K in ("0.0087", "0.0195", "0.028")}
        main_d = rc["0.0195"].where(rc["0.0195"].notna(), dp if c != "F20" else np.nan).dropna()
        tl, th = tstat(main_d), T_HIST[c][0]
        z = (th + tl) / np.sqrt(2) if np.isfinite(tl) else float("nan")
        blocks = [main_d.iloc[i:i + BLOCK].mean() for i in range(0, len(main_d), BLOCK) if len(main_d.iloc[i:i + BLOCK]) == BLOCK]
        worst = min(blocks) if blocks else float("nan")
        ok = np.isfinite(z) and np.sign(th) == np.sign(tl) and z >= 2 and (not blocks or worst >= CATA)
        rcs = "/".join(f"{rc[K].mean():+,.0f}" for K in rc)
        print(f"{c:5} {len(main_d):3d} {dp.mean():+10,.0f} {tstat(dp):6.2f} | {rcs:>34} {tstat(rc['0.0195'].dropna()):8.2f} |"
              f" {th:6.2f} {z:5.2f} {worst:8,.0f}  {'PASS' if ok else 'not yet'}")
    print()
    print("Notes:")
    print("  - Δ = candidate − rebuilt live book, paired per forward day. t = paired daily t.")
    print("  - F20: proxy Δ is 0 by construction (same size); its proxy PnL is an UPPER BOUND: limit-price fill")
    print("    effects show up only in the DA-curve re-clear (research/shadow_eval method), which is what Tier B uses.")
    print(f"  - Tier B: sign(t_hist)=sign(t_live), z=(t_hist+t_live)/√2 ≥ 2, no {BLOCK}-day block with mean Δ < {CATA:,.0f} €/d.")
    for c, (th, src) in T_HIST.items():
        print(f"  - t_hist {c} = {th:+.2f} ({src})")
    print("  - E has t_hist < 0, so Tier B needs t_live < 0 to match signs: as specified it cannot pass on a gain.")


if __name__ == "__main__":
    main()
