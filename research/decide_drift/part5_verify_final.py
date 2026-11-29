"""Part 5: Exact shrink_delta (sf_harness.stats), mechanical decomposition of v2_n1 -> v2_n10 -> v2rs_n10 drop for Option C,
exact current seed weight in live runs/live/v2rb_shat.jsonl, and price-cap 1200 vs 4000 sanity check."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).parent))

from bot import _v2rb_core as core_b  # noqa: E402
from bot import backtest as bk  # noqa: E402
from bot import strategy_v2 as v2  # noqa: E402
from bot import strategy_v2rs as v2rs  # noqa: E402
from bot._v1_backtest import load_curves  # noqa: E402
from sf_harness.stats import evaluate_promote_gate, required_t  # noqa: E402
from part1_hist_and_v2rs import compute_split_drift, plain_t, settle_series  # noqa: E402
from part2_live_and_starvation import load_live_data  # noqa: E402

OUT = Path(__file__).parent
SPRING_DIR = ROOT / "research" / "spring_check"


def main() -> None:
    # 1. Exact shrink_delta from part1_results.json
    res = json.loads((OUT / "part1_results.json").read_text())
    print("=== EXACT MULTIPLE-TESTING ADJUSTMENT (sf_harness.stats shrink_delta & Bonferroni) ===")
    for tag in ("WITH_FEEDS", "WITHOUT_FEEDS"):
        for cfg in ("v2_n1_180MW", "v2_n10_180MW", "v2rs_n10_180MW", "v2rs_n10_60MW"):
            for comp in ("C_a2 - A (ALL 700d)", "C_warm - A (ALL 700d)"):
                if cfg != "v2_n1_180MW" and comp.startswith("C_a2"):
                    continue
                r = res[tag][cfg][comp]
                raw = r["mean_day"]
                se = r["nw_se"]
                nwt = r["nw_t"]
                pt = r["plain_t"]
                print(f"\n  {tag} | {cfg} | {comp}: raw={raw:+.1f} EUR/d, SE(NW)={se:.1f}, plain_t={pt:+.2f}, NW_t={nwt:+.2f}")
                for N, lab in [(9, "test_fixes only"), (19, "spring_check union"), (47, "drift-shift family"), (77, "all drift+overlay unique")]:
                    sh_d = raw - float(np.sqrt(2.0 * np.log(N))) * se
                    req = required_t(N, r["days"], 0.05)
                    print(f"    N={N:2d} ({lab:25s}): req_t={req:.2f} | sqrt(2lnN)={np.sqrt(2*np.log(N)):.2f} | shrink_Δ={sh_d:+8.1f} EUR/d")

    # 2. Exact current seed weight in live runs/live/v2rb_shat.jsonl as of latest day
    rounds, sp, seed_s, live_s, all_s, seed_d, live_d, all_d = load_live_data()
    latest_day = pd.Timestamp(max(rounds.keys()), tz="UTC") + pd.Timedelta(days=2)  # current bidding day ~ latest settled + 2
    for d_str in ("2025-03-17", "2025-03-22", "2025-04-06", "2025-04-10", "2025-04-12"):
        D = pd.Timestamp(d_str, tz="UTC")
        gs = sp[sp["delivery_utc"] + pd.Timedelta(hours=1) <= D - pd.Timedelta(hours=12)]
        dr = core_b.daily_residuals(gs, all_s, D)
        if len(dr) == 0:
            continue
        age = ((D - dr.index) / pd.Timedelta(days=1)).to_numpy(float)
        w = 0.5 ** (age / 10.0)
        is_seed = dr.index <= pd.Timestamp("2025-02-12", tz="UTC")
        seed_w_share = float(w[is_seed].sum() / w.sum())
        n_fresh = int((~is_seed).sum())
        n_seed = int(is_seed.sum())
        sh_all = core_b.shift(gs, all_s, D, 0.5, 10.0, 5, 15.0)
        sh_live_only = core_b.shift(gs, live_s, D, 0.5, 10.0, 5, 15.0)
        print(f"\n  [Live seed weight on {d_str}] n_seed={n_seed}, n_fresh={n_fresh}, "
              f"seed_weight_share={seed_w_share*100:.2f}%, shift(all)={sh_all:.2f}, "
              f"shift(live_only)={sh_live_only if sh_live_only is None else round(sh_live_only, 2)}")

    # 3. Mechanical decomposition of WHY v2_n1 -> v2_n10 -> v2rs_n10 shrinks Option C's 180 MW gain (WITH_FEEDS)
    archive = bk.newest_archive(bk.DEFAULT_HISTORY)
    curves = load_curves(archive)
    df_full = pd.read_parquet(SPRING_DIR / "wf_v2rb_feeds.parquet")
    sh_warm, _ = compute_split_drift(df_full, k=0.5, hl=10.0, cap=15.0)
    df_full["sh_split_warm"] = sh_warm
    df = df_full[df_full["ym"] >= "2023-02"].reset_index(drop=True)
    s_A = df["s_hat"].to_numpy(float)
    s_C = df["s_v2r"].to_numpy(float) + df["sh_split_warm"].to_numpy(float)
    s_B = df["s_v2r"].to_numpy(float)
    mid = df["hour"].between(9, 15).to_numpy()
    spr = df["month"].isin([3, 4, 5, 6]).to_numpy()

    print("\n=== MECHANICAL DECOMPOSITION OF C_warm - A (WITH_FEEDS @ 180 MW): v2_n1 vs v2_n10 vs v2rs_n10 ===")
    for cname, n_ord, lfn, hi in [
        ("v2_n1_hi1200", 1, v2.ladder, 1200.0),
        ("v2_n1_hi4000", 1, v2.ladder, 4000.0),
        ("v2_n10_hi4000", 10, v2.ladder, 4000.0),
        ("v2rs_n10_hi4000", 10, v2rs.ladder, 4000.0),
    ]:
        pA, nA = settle_series(df, s_A, curves, 180.0, n_ord, lfn, hi=hi)
        pC, nC = settle_series(df, s_C, curves, 180.0, n_ord, lfn, hi=hi)
        pB, nB = settle_series(df, s_B, curves, 180.0, n_ord, lfn, hi=hi)
        dCA = pC - pA
        dBA = pB - pA
        # Break down by solar (09-15) vs off-peak, and by whether C_mid hit cap (|sh_C|>=14.99)
        cap_mid = mid & (np.abs(df["sh_split_warm"].to_numpy()) >= 14.999)
        # Also break down by sign agreement with spread on hours where |net_C| > |net_A| vs <
        print(f"  {cname:16s}: C-A ALL={dCA.sum():+9,.0f} | 09-15={dCA[mid].sum():+9,.0f} (spr={dCA[mid & spr].sum():+9,.0f}, non-spr={dCA[mid & ~spr].sum():+9,.0f}) "
              f"| off-peak={dCA[~mid].sum():+9,.0f} (spr={dCA[~mid & spr].sum():+9,.0f}, non-spr={dCA[~mid & ~spr].sum():+9,.0f}) "
              f"| mid_cap_hrs(n={cap_mid.sum()})={dCA[cap_mid].sum():+8,.0f}")
        print(f"  {'':16s}  B-A ALL={dBA.sum():+9,.0f} | 09-15={dBA[mid].sum():+9,.0f} | off-peak={dBA[~mid].sum():+9,.0f}")
        # Check avg fill rate on hours where |s_C| < |s_A| vs |s_C| > |s_A|
        fillA = np.abs(nA) / np.maximum(1e-9, np.minimum(180.0, np.abs(s_A) / (2 * v2.K_REAL)))
        fillC = np.abs(nC) / np.maximum(1e-9, np.minimum(180.0, np.abs(s_C) / (2 * v2.K_REAL)))
        # Specifically on hours where C changes limit/size: compare fill rates
        print(f"  {'':16s}  mean_fill(09-15): A={fillA[mid].mean()*100:.1f}%, C={fillC[mid].mean()*100:.1f}% | "
              f"mean_fill(off): A={fillA[~mid].mean()*100:.1f}%, C={fillC[~mid].mean()*100:.1f}% | "
              f"total_MWh: A={np.abs(nA).sum():,.0f}, C={np.abs(nC).sum():,.0f}")


if __name__ == "__main__":
    main()
