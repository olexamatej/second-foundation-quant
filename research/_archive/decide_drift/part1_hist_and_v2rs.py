"""Adjudication Part 1: Walk-forward historical verification of A (live v2rb), B (K=0 / v2rd), C (split_drift_15).

Verifies:
1. Exact reproduction of Agent 2's test_fixes.py numbers (n=1, v2.ladder, 2023-02..2024-12).
2. Warm-start split drift (computed on full 2023-01..2024-12 before slicing) AND standard 550d window (2023-07..2024-12).
3. Full daily delta distribution, top-5 day concentration, drop-top-5, monthly & quarterly breakdown.
4. Newey-West DM t, moving-block bootstrap p5, 10% trimmed mean (exact sf_harness.stats).
5. Option B (K=0 / v2rd) vs Option A (live v2rb) across full, 550d, spring (Mar-Jun & MAM), spring midday.
6. Interaction with live v2rs (n=10 at 60/180 MW, half of book +20 EUR aggressive) vs v2 ladder (n=10) vs v2 ladder (n=1).

Read-only on repo data; writes only to research/decide_drift/.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from bot import backtest as bk  # noqa: E402
from bot import strategy_v2 as v2  # noqa: E402
from bot import strategy_v2rs as v2rs  # noqa: E402
from bot._v1_backtest import load_curves  # noqa: E402
from bot._v2_backtest import clear_book  # noqa: E402
from bot.impact import REALISED_K_IMBALANCE  # noqa: E402
from sf_harness.stats import evaluate_promote_gate  # noqa: E402

OUT = Path(__file__).parent
SPRING_DIR = ROOT / "research" / "spring_check"


def plain_t(x: pd.Series | np.ndarray) -> float:
    a = np.asarray(x, dtype=float)
    a = a[np.isfinite(a)]
    if len(a) < 2:
        return 0.0
    sd = float(np.std(a, ddof=1))
    return float(np.mean(a) / sd * np.sqrt(len(a))) if sd > 0 else 0.0


def compute_split_drift(
    df: pd.DataFrame,
    k: float = 0.5,
    hl: float = 10.0,
    min_days: int = 5,
    cap: float = 15.0,
    min_mid_h: int = 5,
    min_off_h: int = 14,
) -> tuple[np.ndarray, dict]:
    """Exact split-drift from test_fixes.py (09-15 UTC vs rest), plus diagnostic stats."""
    d = df.copy()
    d["day_dt"] = pd.to_datetime(d["day"], utc=True)
    d["is_mid"] = d["hour"].between(9, 15)
    d["resid"] = d["spread"] - d["s_v2r"]

    mid_g = d[d["is_mid"]].dropna(subset=["resid"]).groupby("day_dt")["resid"].agg(["mean", "count"])
    mid_r = mid_g.loc[mid_g["count"] >= min_mid_h, "mean"]

    off_g = d[~d["is_mid"]].dropna(subset=["resid"]).groupby("day_dt")["resid"].agg(["mean", "count"])
    off_r = off_g.loc[off_g["count"] >= min_off_h, "mean"]

    all_g = d.dropna(subset=["resid"]).groupby("day_dt")["resid"].agg(["mean", "count"])
    all_r = all_g.loc[all_g["count"] >= 20, "mean"]

    def ewma_for_day(series: pd.Series, day_dt: pd.Timestamp) -> tuple[float, int, float, bool]:
        last = day_dt - pd.Timedelta(days=1)  # strictly < D-1 => days <= D-2
        sub = series[(series.index < last) & (series.index >= last - pd.Timedelta(days=120))]
        if len(sub) < min_days:
            return 0.0, len(sub), 0.0, False
        age = ((day_dt - sub.index) / pd.Timedelta(days=1)).to_numpy(float)
        w = 0.5 ** (age / hl)
        neff = float((w.sum() ** 2) / np.sum(w ** 2))
        raw = float(k * np.sum(w * sub.to_numpy()) / np.sum(w))
        clipped = float(np.clip(raw, -cap, cap))
        return clipped, len(sub), neff, abs(raw) >= cap

    uniq_days = sorted(d["day_dt"].unique())
    mid_map, off_map = {}, {}
    mid_diag, off_diag = [], []
    for dd in uniq_days:
        sh_m, n_m, neff_m, cap_m = ewma_for_day(mid_r, dd)
        sh_o, n_o, neff_o, cap_o = ewma_for_day(off_r, dd)
        mid_map[dd] = sh_m
        off_map[dd] = sh_o
        mid_diag.append({"day": dd, "shift": sh_m, "n": n_m, "neff": neff_m, "capped": cap_m})
        off_diag.append({"day": dd, "shift": sh_o, "n": n_o, "neff": neff_o, "capped": cap_o})

    shifts = np.where(d["is_mid"], d["day_dt"].map(mid_map), d["day_dt"].map(off_map)).astype(float)
    diag = {
        "mid_daily_resid_sd": float(mid_r.std(ddof=1)),
        "off_daily_resid_sd": float(off_r.std(ddof=1)),
        "all_daily_resid_sd": float(all_r.std(ddof=1)),
        "mid_off_resid_corr": float(pd.concat([mid_r, off_r], axis=1).dropna().corr().iloc[0, 1]),
        "mid_ar1": float(mid_r.autocorr(1)),
        "off_ar1": float(off_r.autocorr(1)),
        "all_ar1": float(all_r.autocorr(1)),
        "mid_df": pd.DataFrame(mid_diag),
        "off_df": pd.DataFrame(off_diag),
        "mid_qual_days": int(len(mid_r)),
        "off_qual_days": int(len(off_r)),
        "all_qual_days": int(len(all_r)),
        "total_days": int(len(uniq_days)),
    }
    return shifts, diag


def settle_series(
    df: pd.DataFrame,
    s_arr: np.ndarray,
    curves: dict,
    limit: float,
    n_orders: int,
    ladder_fn,
    hi: float = 1200.0,
) -> tuple[np.ndarray, np.ndarray]:
    """Return (hourly_pnl, hourly_net_mw) arrays aligned with df."""
    pnls = np.zeros(len(df), dtype=float)
    nets = np.zeros(len(df), dtype=float)
    d_hats = df["d_hat"].to_numpy(float)
    d_biases = df["d_bias"].to_numpy(float)
    reals = df["realised"].to_numpy(float)
    das = df["da"].to_numpy(float)
    ts = df["delivery_utc"].tolist()

    for i in range(len(df)):
        sf = float(s_arr[i])
        dh = float(d_hats[i])
        if not (np.isfinite(sf) and np.isfinite(dh)):
            continue
        rl = float(reals[i])
        if not np.isfinite(rl):
            continue
        cv = curves.get(ts[i])
        if cv is None:
            continue
        lad = ladder_fn(sf, dh + float(d_biases[i]), limit, n_orders, -500.0, hi)
        if not lad:
            continue
        base, p, fills = clear_book(*cv, lad)
        net = float(sum(f * (1.0 if o[0] == "buy" else -1.0) for f, o in zip(fills, lad)))
        da_eff = float(das[i]) + (p - base)
        real_eff = rl - REALISED_K_IMBALANCE * net
        pnls[i] = net * (real_eff - da_eff)
        nets[i] = net
    return pnls, nets


def analyze_delta(
    cand_daily: pd.Series,
    base_daily: pd.Series,
    label: str,
) -> dict:
    """Comprehensive paired daily analysis of cand - base."""
    common = cand_daily.index.intersection(base_daily.index).sort_values()
    c = cand_daily.loc[common]
    b = base_daily.loc[common]
    d = c - b
    arr = d.to_numpy(float)
    n = len(arr)

    gate = evaluate_promote_gate(
        b.to_numpy(float),
        c.to_numpy(float),
        higher_is_better=True,
        baseline_run_id="base",
        n_trials=1,
        n_tried=1,
        risk_penalty=0.0,
    )

    # Top-5 positive days concentration
    order_desc = d.sort_values(ascending=False)
    top5 = order_desc.head(5)
    top10 = order_desc.head(10)
    bot5 = order_desc.tail(5)
    tot = float(d.sum())
    top5_sum = float(top5.sum())
    drop_top5 = d.drop(index=top5.index)
    gate_drop5 = evaluate_promote_gate(
        b.drop(index=top5.index).to_numpy(float),
        c.drop(index=top5.index).to_numpy(float),
        higher_is_better=True,
        baseline_run_id="base",
        n_trials=1,
        n_tried=1,
        risk_penalty=0.0,
    )

    # Also symmetric trim (drop top 5 AND bottom 5)
    sym_drop = d.drop(index=top5.index.union(bot5.index))

    q = np.quantile(arr, [0.0, 0.05, 0.25, 0.50, 0.75, 0.95, 1.0])
    cum_c, cum_b = c.cumsum(), b.cumsum()
    dd_c = float((cum_c - cum_c.cummax()).min())
    dd_b = float((cum_b - cum_b.cummax()).min())

    return {
        "label": label,
        "days": n,
        "cand_tot": round(float(c.sum())),
        "base_tot": round(float(b.sum())),
        "diff_tot": round(tot),
        "mean_day": round(float(arr.mean()), 1),
        "sd_day": round(float(arr.std(ddof=1)), 1),
        "plain_t": round(plain_t(arr), 3),
        "nw_t": round(float(gate.dm_stat), 3),
        "nw_p2": round(float(gate.dm_p), 4),
        "nw_se": round(float(gate.se), 1),
        "boot_p5": round(float(gate.bootstrap_p5), 1),
        "trim10_day": round(float(gate.trimmed_delta), 1),
        "win_pct": round(float((arr > 0).mean() * 100), 1),
        "loss_pct": round(float((arr < 0).mean() * 100), 1),
        "zero_pct": round(float((arr == 0).mean() * 100), 1),
        "q_min": round(float(q[0])),
        "q_p05": round(float(q[1])),
        "q_p25": round(float(q[2])),
        "q_med": round(float(q[3])),
        "q_p75": round(float(q[4])),
        "q_p95": round(float(q[5])),
        "q_max": round(float(q[6])),
        "top5_sum": round(top5_sum),
        "top5_share": round(top5_sum / tot, 3) if abs(tot) > 1 else None,
        "top10_sum": round(float(top10.sum())),
        "bot5_sum": round(float(bot5.sum())),
        "drop_top5_sum": round(float(drop_top5.sum())),
        "drop_top5_mean": round(float(drop_top5.mean()), 1),
        "drop_top5_plain_t": round(plain_t(drop_top5), 3),
        "drop_top5_nw_t": round(float(gate_drop5.dm_stat), 3),
        "sym_drop5_sum": round(float(sym_drop.sum())),
        "sym_drop5_plain_t": round(plain_t(sym_drop), 3),
        "top5_days": [(str(k), round(float(v))) for k, v in top5.items()],
        "bot5_days": [(str(k), round(float(v))) for k, v in bot5.items()],
        "worst_day_cand": round(float(c.min())),
        "worst_day_base": round(float(b.min())),
        "maxdd_cand": round(dd_c),
        "maxdd_base": round(dd_b),
    }


def main() -> None:
    t0 = time.time()
    archive = bk.newest_archive(bk.DEFAULT_HISTORY)
    curves = load_curves(archive)

    all_results = {}

    for tag, fname in [("WITH_FEEDS", "wf_v2rb_feeds.parquet"), ("WITHOUT_FEEDS", "wf_v2rb_nofeeds.parquet")]:
        print(f"\n{'=' * 100}\nDATASET: {tag} ({fname})\n{'=' * 100}")
        df_full = pd.read_parquet(SPRING_DIR / fname)

        # Warm-start split drift on full 2023-01..2024-12
        sh_split_warm_full, diag_warm = compute_split_drift(df_full, k=0.5, hl=10.0, cap=15.0)
        df_full["sh_split_warm"] = sh_split_warm_full

        # Slice 2023-02..2024-12 (exact Agent 2 window)
        df = df_full[df_full["ym"] >= "2023-02"].reset_index(drop=True)
        # Agent 2's exact split drift (computed AFTER slicing >= 2023-02)
        sh_split_a2, diag_a2 = compute_split_drift(df, k=0.5, hl=10.0, cap=15.0)

        print(f"Days in 2023-02..2024-12: {df['day'].nunique()} ({len(df)} hrs)")
        print(f"Warm vs A2 split_drift max diff after 2023-02-15: "
              f"{np.max(np.abs(df.loc[df['day'] >= '2023-02-15', 'sh_split_warm'].to_numpy() - sh_split_a2[df['day'] >= '2023-02-15'])):.4f}")
        print(f"Warm vs A2 split_drift max diff on 2023-02-01..14: "
              f"{np.max(np.abs(df.loc[df['day'] < '2023-02-15', 'sh_split_warm'].to_numpy() - sh_split_a2[df['day'] < '2023-02-15'])):.4f}")

        # Diagnostic stats on block residuals & shift behavior (2023-02..2024-12 warm)
        md = diag_warm["mid_df"]
        od = diag_warm["off_df"]
        md2 = md[md["day"] >= pd.Timestamp("2023-02-01", tz="UTC")]
        od2 = od[od["day"] >= pd.Timestamp("2023-02-01", tz="UTC")]
        flat_d = df.groupby("day")["drift"].first()
        print("\n[Block Residual & Shift Diagnostics (2023-02..2024-12)]")
        print(f"  Daily resid SD: all_24h={diag_warm['all_daily_resid_sd']:.2f}, "
              f"mid_09-15={diag_warm['mid_daily_resid_sd']:.2f} ({diag_warm['mid_daily_resid_sd']/diag_warm['all_daily_resid_sd']:.2f}x), "
              f"off_17h={diag_warm['off_daily_resid_sd']:.2f}")
        print(f"  Daily resid AR(1): all_24h={diag_warm['all_ar1']:+.3f}, "
              f"mid_09-15={diag_warm['mid_ar1']:+.3f}, off_17h={diag_warm['off_ar1']:+.3f}, "
              f"same-day corr(mid,off)={diag_warm['mid_off_resid_corr']:+.3f}")
        print(f"  Shift SD: flat={flat_d.std():.2f}, mid={md2['shift'].std():.2f}, off={od2['shift'].std():.2f}")
        print(f"  Shift |Δday| mean/p95: flat={flat_d.diff().abs().mean():.2f}/{flat_d.diff().abs().quantile(0.95):.2f}, "
              f"mid={md2['shift'].diff().abs().mean():.2f}/{md2['shift'].diff().abs().quantile(0.95):.2f}, "
              f"off={od2['shift'].diff().abs().mean():.2f}/{od2['shift'].diff().abs().quantile(0.95):.2f}")
        print(f"  Cap hits (|shift|==15): flat={(flat_d.abs() >= 14.999).sum()}/{len(flat_d)} ({(flat_d.abs()>=14.999).mean()*100:.1f}%), "
              f"mid={md2['capped'].sum()}/{len(md2)} ({md2['capped'].mean()*100:.1f}%), "
              f"off={od2['capped'].sum()}/{len(od2)} ({od2['capped'].mean()*100:.1f}%)")
        print(f"  Days with < MIN_DAYS (5) in full 2023-01..2024-12: "
              f"mid={(md['n'] < 5).sum()}/{len(md)}, off={(od['n'] < 5).sum()}/{len(od)}")
        print(f"  Qualifying days (min_h met) in full 2023-01..2024-12: "
              f"all24(>=20h)={diag_warm['all_qual_days']}/{diag_warm['total_days']}, "
              f"mid(>=5h)={diag_warm['mid_qual_days']}/{diag_warm['total_days']}, "
              f"off(>=14h)={diag_warm['off_qual_days']}/{diag_warm['total_days']}")

        s_A = df["s_hat"].to_numpy(float)             # Option A: live v2rb (uniform shift k=0.5, hl=10, cap=15)
        s_B = df["s_v2r"].to_numpy(float)             # Option B: K=0 (exact v2rd)
        s_C_a2 = s_B + sh_split_a2                    # Option C (exact Agent 2 cold-Feb1)
        s_C_warm = s_B + df["sh_split_warm"].to_numpy(float)  # Option C (warm Jan history)

        variants = {
            "A_v2rb": s_A,
            "B_k0_v2rd": s_B,
            "C_split_a2": s_C_a2,
            "C_split_warm": s_C_warm,
        }

        # Book configurations:
        # 1) v2_n1: Agent 2's exact config (v2.ladder, n=1 at 20/60/180)
        # 2) v2_liveN: v2.ladder with live order counts (n=1 at 20, n=10 at 60/180)
        # 3) v2rs_liveN: LIVE v2rs.ladder with live order counts (n=1 at 20, n=10 at 60/180)
        configs = [
            ("v2_n1", 20.0, 1, v2.ladder),
            ("v2_n1", 60.0, 1, v2.ladder),
            ("v2_n1", 180.0, 1, v2.ladder),
            ("v2_n10", 60.0, 10, v2.ladder),
            ("v2_n10", 180.0, 10, v2.ladder),
            ("v2rs_n10", 60.0, 10, v2rs.ladder),
            ("v2rs_n10", 180.0, 10, v2rs.ladder),
        ]

        day_s = df["day"]
        ym_s = df["ym"]
        spr_mask = df["month"].isin([3, 4, 5, 6]).to_numpy()
        mam_mask = df["month"].isin([3, 4, 5]).to_numpy()
        mid_mask = df["hour"].between(9, 15).to_numpy()
        spmid_mask = spr_mask & mid_mask
        w550_mask = (df["day"] >= "2023-07-01").to_numpy()

        tag_res = {}
        for cfg_name, L, n_ord, lfn in configs:
            key = f"{cfg_name}_{int(L)}MW"
            hr_pnl = {}
            hr_net = {}
            daily = {}
            daily_spr = {}
            daily_mam = {}
            daily_spmid = {}
            daily_550 = {}
            for vname, s_arr in variants.items():
                p, net = settle_series(df, s_arr, curves, L, n_ord, lfn, hi=1200.0)
                hr_pnl[vname] = p
                hr_net[vname] = net
                daily[vname] = pd.Series(p, index=day_s).groupby(level=0).sum()
                daily_spr[vname] = pd.Series(p[spr_mask], index=day_s.to_numpy()[spr_mask]).groupby(level=0).sum()
                daily_mam[vname] = pd.Series(p[mam_mask], index=day_s.to_numpy()[mam_mask]).groupby(level=0).sum()
                daily_spmid[vname] = pd.Series(p[spmid_mask], index=day_s.to_numpy()[spmid_mask]).groupby(level=0).sum()
                daily_550[vname] = pd.Series(p[w550_mask], index=day_s.to_numpy()[w550_mask]).groupby(level=0).sum()

            print(f"\n--- {tag} | {key} ---")
            comp_list = [
                ("C_a2 - A (ALL 700d)", daily["C_split_a2"], daily["A_v2rb"]),
                ("C_warm - A (ALL 700d)", daily["C_split_warm"], daily["A_v2rb"]),
                ("C_warm - A (550d 23-07+)", daily_550["C_split_warm"], daily_550["A_v2rb"]),
                ("C_warm - A (Spring Mar-Jun)", daily_spr["C_split_warm"], daily_spr["A_v2rb"]),
                ("C_warm - A (Spring 09-15)", daily_spmid["C_split_warm"], daily_spmid["A_v2rb"]),
                ("B(K=0) - A (ALL 700d)", daily["B_k0_v2rd"], daily["A_v2rb"]),
                ("B(K=0) - A (550d 23-07+)", daily_550["B_k0_v2rd"], daily_550["A_v2rb"]),
                ("B(K=0) - A (Spring Mar-Jun)", daily_spr["B_k0_v2rd"], daily_spr["A_v2rb"]),
                ("B(K=0) - A (Spring MAM)", daily_mam["B_k0_v2rd"], daily_mam["A_v2rb"]),
                ("B(K=0) - A (Spring 09-15)", daily_spmid["B_k0_v2rd"], daily_spmid["A_v2rb"]),
                ("C_warm - B(K=0) (ALL 700d)", daily["C_split_warm"], daily["B_k0_v2rd"]),
            ]
            rows = []
            cfg_dict = {}
            for clab, cs, bs in comp_list:
                r = analyze_delta(cs, bs, clab)
                cfg_dict[clab] = r
                rows.append({
                    "comp": clab,
                    "d": r["days"],
                    "diff": r["diff_tot"],
                    "mean/d": r["mean_day"],
                    "t": r["plain_t"],
                    "nw_t": r["nw_t"],
                    "boot_p5": r["boot_p5"],
                    "trim10": r["trim10_day"],
                    "win%": r["win_pct"],
                    "top5_sum": r["top5_sum"],
                    "top5_sh": r["top5_share"],
                    "no_top5": r["drop_top5_sum"],
                    "no_top5_t": r["drop_top5_plain_t"],
                    "no_top5_nwt": r["drop_top5_nw_t"],
                })
            print(pd.DataFrame(rows).to_string(index=False))

            # Print detailed distribution & monthly breakdown for key 180 MW comparisons
            if L == 180.0 and cfg_name in ("v2_n1", "v2_n10", "v2rs_n10"):
                for cname in ("C_a2 - A (ALL 700d)", "C_warm - A (ALL 700d)", "B(K=0) - A (ALL 700d)"):
                    r = cfg_dict[cname]
                    print(f"  [{cname}] quantiles(min/p05/p25/med/p75/p95/max): "
                          f"{r['q_min']:+,}/{r['q_p05']:+,}/{r['q_p25']:+,}/{r['q_med']:+,}/{r['q_p75']:+,}/{r['q_p95']:+,}/{r['q_max']:+,} "
                          f"| sym_drop5={r['sym_drop5_sum']:+,} (t={r['sym_drop5_plain_t']:+.2f})")
                    print(f"    top5 days: {r['top5_days']}")
                    print(f"    bot5 days: {r['bot5_days']}")
                    print(f"    worst_day cand={r['worst_day_cand']:+,} vs base={r['worst_day_base']:+,} | "
                          f"maxDD cand={r['maxdd_cand']:+,} vs base={r['maxdd_base']:+,}")

                # Monthly breakdown of C_warm - A and B - A
                d_ca = daily["C_split_warm"] - daily["A_v2rb"]
                d_ba = daily["B_k0_v2rd"] - daily["A_v2rb"]
                ym_idx = pd.Series(d_ca.index).str[:7].to_numpy()
                m_df = pd.DataFrame({
                    "C-A": d_ca.groupby(ym_idx).sum().round(0),
                    "C-A_t": d_ca.groupby(ym_idx).apply(plain_t).round(2),
                    "B-A": d_ba.groupby(ym_idx).sum().round(0),
                    "B-A_t": d_ba.groupby(ym_idx).apply(plain_t).round(2),
                })
                if cfg_name in ("v2_n1", "v2rs_n10"):
                    print(f"\n  Monthly breakdown ({tag} {key}):")
                    print(m_df.to_string())

            # Sign-flip & fill interaction check for v2_n10 vs v2rs_n10
            if cfg_name in ("v2_n10", "v2rs_n10"):
                s_a_arr, s_b_arr, s_c_arr = variants["A_v2rb"], variants["B_k0_v2rd"], variants["C_split_warm"]
                flip_ba = (np.sign(s_a_arr) != np.sign(s_b_arr)) & (s_a_arr != 0) & (s_b_arr != 0)
                flip_ca = (np.sign(s_a_arr) != np.sign(s_c_arr)) & (s_a_arr != 0) & (s_c_arr != 0)
                diff_ba_hr = hr_pnl["B_k0_v2rd"] - hr_pnl["A_v2rb"]
                diff_ca_hr = hr_pnl["C_split_warm"] - hr_pnl["A_v2rb"]
                print(f"  [Mechanism {key}] fill_MWh: A={np.abs(hr_net['A_v2rb']).sum():,.0f} "
                      f"B={np.abs(hr_net['B_k0_v2rd']).sum():,.0f} C={np.abs(hr_net['C_split_warm']).sum():,.0f}")
                print(f"    B-A on sign-flip hrs (n={flip_ba.sum()}): {diff_ba_hr[flip_ba].sum():+,.0f} | "
                      f"non-flip: {diff_ba_hr[~flip_ba].sum():+,.0f}")
                print(f"    C-A on sign-flip hrs (n={flip_ca.sum()}): {diff_ca_hr[flip_ca].sum():+,.0f} | "
                      f"non-flip: {diff_ca_hr[~flip_ca].sum():+,.0f}")
                # Check where A flipped away from B (v2rb shift flipped v2r's side)
                a_wrong_flip = flip_ba & (np.sign(s_a_arr) != np.sign(df["spread"].to_numpy()))
                a_right_flip = flip_ba & (np.sign(s_a_arr) == np.sign(df["spread"].to_numpy()))
                print(f"    v2rb shift flips vs v2r: right={a_right_flip.sum()} (A-B={(-diff_ba_hr[a_right_flip]).sum():+,.0f}), "
                      f"wrong={a_wrong_flip.sum()} (A-B={(-diff_ba_hr[a_wrong_flip]).sum():+,.0f})")

            tag_res[key] = cfg_dict

        # Direct v2rs vs v2_n10 interaction summary
        for L in (60.0, 180.0):
            k_v2 = f"v2_n10_{int(L)}MW"
            k_rs = f"v2rs_n10_{int(L)}MW"
            print(f"\n[v2rs INTERACTION SUMMARY: {tag} @ {int(L)} MW (n=10)]")
            for comp in ("C_warm - A (ALL 700d)", "B(K=0) - A (ALL 700d)", "C_warm - A (Spring Mar-Jun)", "B(K=0) - A (Spring Mar-Jun)"):
                r2 = tag_res[k_v2][comp]
                rrs = tag_res[k_rs][comp]
                print(f"  {comp:28s}: v2_n10 Δ={r2['diff_tot']:+9,} (t={r2['plain_t']:+.2f}, nw={r2['nw_t']:+.2f}) | "
                      f"v2rs Δ={rrs['diff_tot']:+9,} (t={rrs['plain_t']:+.2f}, nw={rrs['nw_t']:+.2f}) | "
                      f"interaction={rrs['diff_tot'] - r2['diff_tot']:+9,}")

        all_results[tag] = tag_res

    (OUT / "part1_results.json").write_text(json.dumps(all_results, indent=2))
    print(f"\nDone Part 1 in {time.time() - t0:.1f}s -> {OUT / 'part1_results.json'}")


if __name__ == "__main__":
    main()
