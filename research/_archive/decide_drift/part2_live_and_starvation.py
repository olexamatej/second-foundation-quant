"""Adjudication Part 2: Live 2025 full replay (early 01-05..02-12 + ALL late 03-15..latest),
cold-start / stale-seed / restart failure mode quantification for Option A vs B vs C,
and multiple-testing adjustment calculator.

Read-only on bot/, runs/, deploy/, data/; writes only to research/decide_drift/.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from bot import _v1_core as v1  # noqa: E402
from bot import _v2rb_core as core_b  # noqa: E402
from bot import strategy_v2 as v2  # noqa: E402
from bot import strategy_v2rd as v2rd  # noqa: E402
from bot import strategy_v2rs as v2rs  # noqa: E402
from sf_harness.stats import evaluate_promote_gate, required_t  # noqa: E402

OUT = Path(__file__).parent
K_REAL = v2.K_REAL
K_DA = 0.0087
LIVE_HOURS = ROOT / "research/scripts/live_impact/cache/live_hours.csv"


def plain_t(x) -> float:
    a = np.asarray(x, dtype=float)
    a = a[np.isfinite(a)]
    if len(a) < 2:
        return 0.0
    sd = float(np.std(a, ddof=1))
    return float(np.mean(a) / sd * np.sqrt(len(a))) if sd > 0 else 0.0


def load_live_data():
    by_r = {}
    for line in (ROOT / "runs/live/pnl.jsonl").read_text().splitlines():
        if line.strip():
            r = json.loads(line)
            if not r.get("voided_by"):
                by_r[r["round"]] = r
    rounds = {r["day"]: r for r in sorted(by_r.values(), key=lambda x: (x["day"], x.get("submitted_utc", "")))}

    lh = pd.read_csv(LIVE_HOURS)
    lh["t"] = pd.to_datetime(lh["delivery_start"], utc=True)

    # All settled spreads (history + live_hours + pnl.jsonl)
    sp_live = [
        (pd.Timestamp(f"{d} {int(h['hour']):02d}:00", tz="UTC"), float(h["realised"]) - float(h["da"]), float(h["da"]))
        for d, r in rounds.items()
        for h in r["hours"]
        if h.get("realised") is not None and h.get("da") is not None
    ]
    sp_lh = lh[lh["realised_available"]][["t", "spread_eur_mwh", "day_ahead_price_eur_mwh"]].set_axis(
        ["delivery_utc", "spread", "da"], axis=1
    )
    sp_hist = v1.history_spreads().assign(da=np.nan)
    sp = pd.concat([sp_hist, sp_lh, pd.DataFrame(sp_live, columns=["delivery_utc", "spread", "da"])], ignore_index=True)
    sp = sp.drop_duplicates("delivery_utc", keep="last").sort_values("delivery_utc", ignore_index=True)

    # Seed + live S_hat store
    seed = pd.read_parquet(ROOT / "research/drift_fix/shat_v2r_live.parquet")
    seed["delivery_utc"] = pd.to_datetime(seed["delivery_utc"], utc=True)
    seed_s = pd.Series(seed["s_hat"].to_numpy(float), index=pd.DatetimeIndex(seed["delivery_utc"]))
    seed_d = pd.Series(seed["d_hat"].to_numpy(float), index=pd.DatetimeIndex(seed["delivery_utc"]))

    sh_rows = []
    for line in (ROOT / "runs/live/v2rb_shat.jsonl").read_text().splitlines():
        try:
            r = json.loads(line)
            v = float(r["s_hat"])
            if np.isfinite(v):
                sh_rows.append((pd.Timestamp(r["delivery_utc"]).tz_convert("UTC"), v))
        except Exception:
            pass
    live_s = pd.Series([v for _, v in sh_rows], index=pd.DatetimeIndex([t for t, _ in sh_rows]))
    live_s = live_s[~live_s.index.duplicated(keep="last")].sort_index()

    dh_rows = []
    for line in (ROOT / "runs/live/v2rd_dhat.jsonl").read_text().splitlines():
        try:
            r = json.loads(line)
            v = float(r["d_hat"])
            if np.isfinite(v):
                dh_rows.append((pd.Timestamp(r["delivery_utc"]).tz_convert("UTC"), v))
        except Exception:
            pass
    live_d = pd.Series([v for _, v in dh_rows], index=pd.DatetimeIndex([t for t, _ in dh_rows]))
    live_d = live_d[~live_d.index.duplicated(keep="last")].sort_index()

    all_s = pd.concat([seed_s[~seed_s.index.isin(live_s.index)], live_s]).sort_index()
    all_d = pd.concat([seed_d[~seed_d.index.isin(live_d.index)], live_d]).sort_index()
    return rounds, sp, seed_s, live_s, all_s, seed_d, live_d, all_d


def split_shift_for_day(
    gs: pd.DataFrame,
    shat: pd.Series,
    day: pd.Timestamp,
    k: float = 0.5,
    hl: float = 10.0,
    min_days: int = 5,
    cap: float = 15.0,
    min_mid_h: int = 5,
    min_off_h: int = 14,
) -> tuple[float | None, float | None, dict]:
    """Exact live-compatible Option C split shift for delivery day `day` (days <= D-2, 120d window)."""
    sp = gs.dropna(subset=["spread"])
    t = pd.DatetimeIndex(pd.to_datetime(sp["delivery_utc"], utc=True))
    last = day - pd.Timedelta(days=1)  # strictly < D-1 => days <= D-2
    s = pd.Series(sp["spread"].to_numpy(float), index=t)
    s = s[(s.index < last) & (s.index >= last - pd.Timedelta(days=120))]
    s = s[~s.index.duplicated(keep="last")]
    r = (s - shat.reindex(s.index)).dropna()

    def block_ewma(r_sub: pd.Series, min_h: int):
        if len(r_sub) == 0:
            return None, 0, 0.0, 0.0, 0.0
        g = r_sub.groupby(r_sub.index.floor("D")).agg(["mean", "count"])
        g = g.loc[g["count"] >= min_h, "mean"]
        if len(g) < min_days:
            return None, len(g), 0.0, 0.0, 0.0
        age = ((day - g.index) / pd.Timedelta(days=1)).to_numpy(float)
        w = 0.5 ** (age / hl)
        neff = float((w.sum() ** 2) / np.sum(w ** 2))
        max_w_share = float(w.max() / w.sum())
        raw = float(k * np.sum(w * g.to_numpy()) / np.sum(w))
        return float(np.clip(raw, -cap, cap)), len(g), neff, max_w_share, raw

    is_mid = r.index.hour.isin(range(9, 16))
    sh_m, n_m, neff_m, mw_m, raw_m = block_ewma(r[is_mid], min_mid_h)
    sh_o, n_o, neff_o, mw_o, raw_o = block_ewma(r[~is_mid], min_off_h)
    sh_a, n_a, neff_a, mw_a, raw_a = block_ewma(r, 20)
    info = {
        "n_mid": n_m, "neff_mid": round(neff_m, 2), "maxw_mid": round(mw_m, 3), "raw_mid": round(raw_m, 2),
        "n_off": n_o, "neff_off": round(neff_o, 2), "maxw_off": round(mw_o, 3), "raw_off": round(raw_o, 2),
        "n_all": n_a, "neff_all": round(neff_a, 2), "maxw_all": round(mw_a, 3), "raw_all": round(raw_a, 2),
        "sh_all": sh_a,
    }
    return sh_m, sh_o, info


def replay_live_book(
    s_val: float,
    d_ref: float,
    limit: float,
    n_ord: int,
    ladder_fn,
    da0: float,
    real0: float,
    use_kda: bool = True,
) -> tuple[float, float]:
    """Fill & PnL model matching research/sizing/live_replay_late.py (with optional K_DA)."""
    ob = ladder_fn(s_val, d_ref, limit, n_ord, -500.0, 4000.0)
    if not ob:
        return 0.0, 0.0
    ob = sorted(ob, key=lambda o: -o[1] if o[0] == "buy" else o[1])
    kda = K_DA if use_kda else 0.0
    net = 0.0
    for side, lim, vol in ob:
        sg = 1.0 if side == "buy" else -1.0
        dap = da0 + kda * (net + sg * vol)
        if (lim >= dap) if sg > 0 else (lim <= dap):
            net += sg * vol
        else:
            break
    pnl = net * (real0 - K_REAL * net - (da0 + kda * net))
    return pnl, net


def main() -> None:
    t0 = time.time()
    rounds, sp, seed_s, live_s, all_s, seed_d, live_d, all_d = load_live_data()

    days_all = sorted(rounds.keys())
    print(f"Live settled rounds: {len(days_all)} ({days_all[0]} .. {days_all[-1]})")
    print(f"Seed S_hat: {seed_s.index.min().date()} .. {seed_s.index.max().date()} ({seed_s.index.floor('D').nunique()} days)")
    print(f"Live S_hat: {live_s.index.min().date()} .. {live_s.index.max().date()} ({live_s.index.floor('D').nunique()} days)")
    print(f"Live D_hat: {live_d.index.min().date()} .. {live_d.index.max().date()} ({live_d.index.floor('D').nunique()} days)")

    # Print recent settled days (Mar 15 onward)
    print("\nRecent settled live rounds (2025-03-15 onward):")
    for d in [d for d in days_all if d >= "2025-03-15"]:
        r = rounds[d]
        hrs = r["hours"]
        sps = [h["realised"] - h["da"] for h in hrs if h.get("realised") is not None and h.get("da") is not None]
        sol_sps = [h["realised"] - h["da"] for h in hrs if int(h["hour"]) in range(9, 16) and h.get("realised") is not None]
        off_sps = [h["realised"] - h["da"] for h in hrs if int(h["hour"]) not in range(9, 16) and h.get("realised") is not None]
        print(f"  {d} strat={str(r.get('strategy')):12s} live_pnl={r.get('pnl_eur',0):+9.1f} "
              f"sp_all={np.mean(sps):+6.1f} sp_sol={np.mean(sol_sps):+6.1f} sp_off={np.mean(off_sps):+6.1f}")

    # =========================================================================
    # 1. LIVE REPLAY: Early (01-05..02-12) + Late (03-15..latest)
    #    Test BOTH with actual stale seed (all_s) AND no-seed late (live_s only)
    # =========================================================================
    dhat_dict = dict(zip(all_d.index, all_d.to_numpy(float)))
    sp_da = sp.dropna(subset=["da"])[["delivery_utc", "da"]].copy()

    replay_days = []
    for d in days_all:
        if d < "2025-01-05":
            continue
        r = rounds[d]
        H = pd.DataFrame(r["hours"])
        if len(H) < 20 or "realised" not in H:
            continue
        H["t"] = pd.to_datetime(d + " " + H["hour"].astype(str).str.zfill(2) + ":00", utc=True)
        H = H[H["t"].isin(all_s.index) & H["t"].isin(all_d.index) & H["realised"].notna() & H["da"].notna()]
        if len(H) >= 20:
            replay_days.append((d, r, H))

    print(f"\nReplayable live days with exact S_v2r + D_hat: {len(replay_days)} "
          f"(early={sum(1 for d,_,_ in replay_days if d < '2025-03-01')}, "
          f"late={sum(1 for d,_,_ in replay_days if d >= '2025-03-01')})")

    # Inspect day-by-day shifts on late days (03-15..latest): stale-seed vs clean-noseed
    print("\n=== LATE LIVE SHIFT COMPARISON (2025-03-15..latest): STALE SEED (actual) vs CLEAN NO-SEED ===")
    shift_rows = []
    for d, r, H in replay_days:
        if d < "2025-03-15":
            continue
        D = pd.Timestamp(d, tz="UTC")
        gate = D - pd.Timedelta(hours=12)
        gs = sp[sp["delivery_utc"] + pd.Timedelta(hours=1) <= gate]
        # Actual store (seed ending 02-12 + live_s starting 03-15)
        sh_a = core_b.shift(gs, all_s, D, 0.5, 10.0, 5, 15.0)
        sh_cm, sh_co, info_st = split_shift_for_day(gs, all_s, D)
        # Clean no-seed store (live_s only, starting 03-15)
        sh_a_ns = core_b.shift(gs, live_s, D, 0.5, 10.0, 5, 15.0)
        sh_cm_ns, sh_co_ns, info_ns = split_shift_for_day(gs, live_s, D)

        # Realised residuals of day D (for context)
        res_all = (H["realised"] - H["da"] - all_s.loc[H["t"]].to_numpy()).mean()
        is_m = H["t"].dt.hour.isin(range(9, 16))
        res_mid = (H.loc[is_m, "realised"] - H.loc[is_m, "da"] - all_s.loc[H.loc[is_m, "t"]].to_numpy()).mean()
        res_off = (H.loc[~is_m, "realised"] - H.loc[~is_m, "da"] - all_s.loc[H.loc[~is_m, "t"]].to_numpy()).mean()

        shift_rows.append({
            "day": d,
            "res_all": round(res_all, 1),
            "res_mid": round(res_mid, 1),
            "res_off": round(res_off, 1),
            "A_stale": round(sh_a or 0.0, 2),
            "Cm_stale": round(sh_cm or 0.0, 2),
            "Co_stale": round(sh_co or 0.0, 2),
            "raw_Cm": info_st["raw_mid"],
            "maxw_st": info_st["maxw_all"],
            "neff_st": info_st["neff_all"],
            "A_noseed": None if sh_a_ns is None else round(sh_a_ns, 2),
            "Cm_noseed": None if sh_cm_ns is None else round(sh_cm_ns, 2),
            "Co_noseed": None if sh_co_ns is None else round(sh_co_ns, 2),
        })
    sdf = pd.DataFrame(shift_rows)
    print(sdf.to_string(index=False))

    # Block residual stats on ALL replayable live days
    live_res_rows = []
    for d, r, H in replay_days:
        res = H["realised"].to_numpy(float) - H["da"].to_numpy(float) - all_s.loc[H["t"]].to_numpy(float)
        is_m = H["t"].dt.hour.isin(range(9, 16)).to_numpy()
        live_res_rows.append({
            "day": d,
            "era": "early_JF" if d < "2025-03-01" else "late_MA",
            "r_all": float(np.mean(res)),
            "r_mid": float(np.mean(res[is_m])),
            "r_off": float(np.mean(res[~is_m])),
        })
    lrdf = pd.DataFrame(live_res_rows)
    print("\n=== LIVE DAILY RESIDUAL (spread - S_v2r) BLOCK STATS ===")
    for era in ("early_JF", "late_MA", "ALL"):
        sub = lrdf if era == "ALL" else lrdf[lrdf["era"] == era]
        print(f"  {era:8s} (n={len(sub):2d}): mean(all/mid/off)={sub['r_all'].mean():+5.1f}/{sub['r_mid'].mean():+5.1f}/{sub['r_off'].mean():+5.1f} | "
              f"SD(all/mid/off)={sub['r_all'].std():5.1f}/{sub['r_mid'].std():5.1f}/{sub['r_off'].std():5.1f} | "
              f"corr(mid,off)={sub['r_mid'].corr(sub['r_off']):+.2f}")

    # Full live replay across (A_stale, B_k0, C_stale, A_noseed, C_noseed) x (20/60/180 MW) x (v2 / v2rs)
    rows = []
    for d, r, H in replay_days:
        D = pd.Timestamp(d, tz="UTC")
        gate = D - pd.Timedelta(hours=12)
        gs = sp[sp["delivery_utc"] + pd.Timedelta(hours=1) <= gate]
        b, nb = v2rd.bias(sp_da, gate, dhat_dict)
        b_eff = float(b) if (nb >= v2rd.MIN_HOURS and np.isfinite(b) and abs(b) <= v2rd.MAX_ABS_BIAS) else 0.0

        sh_a = core_b.shift(gs, all_s, D, 0.5, 10.0, 5, 15.0) or 0.0
        sh_cm, sh_co, _ = split_shift_for_day(gs, all_s, D)
        sh_cm, sh_co = sh_cm or 0.0, sh_co or 0.0

        # No-seed (for late period): what if seed hadn't existed?
        st_ns = live_s if d >= "2025-03-01" else seed_s
        sh_a_ns = core_b.shift(gs, st_ns, D, 0.5, 10.0, 5, 15.0) or 0.0
        sh_cm_ns, sh_co_ns, _ = split_shift_for_day(gs, st_ns, D)
        sh_cm_ns, sh_co_ns = sh_cm_ns or 0.0, sh_co_ns or 0.0

        s0_arr = all_s.loc[H["t"]].to_numpy(float)
        dh_arr = all_d.loc[H["t"]].to_numpy(float)
        hrs_arr = H["t"].dt.hour.to_numpy(int)

        for idx_i, h in enumerate(H.itertuples(index=False)):
            own = (float(h.filled or 0.0)) * (1.0 if h.side == "buy" else -1.0)
            real0 = float(h.realised) + K_REAL * own
            da0 = float(h.da) - K_DA * own
            s0, dh, hr = float(s0_arr[idx_i]), float(dh_arr[idx_i]), int(hrs_arr[idx_i])
            is_m = 9 <= hr <= 15

            s_map = {
                "A_v2rb": s0 + sh_a,
                "B_k0": s0,
                "C_split": s0 + (sh_cm if is_m else sh_co),
                "A_noseed": s0 + sh_a_ns,
                "C_noseed": s0 + (sh_cm_ns if is_m else sh_co_ns),
            }
            for vname, sv in s_map.items():
                for cfg, L, n_ord, lfn in [
                    ("v2_20", 20.0, 1, v2.ladder),
                    ("v2_60", 60.0, 10, v2.ladder),
                    ("v2_180", 180.0, 10, v2.ladder),
                    ("v2rs_60", 60.0, 10, v2rs.ladder),
                    ("v2rs_180", 180.0, 10, v2rs.ladder),
                ]:
                    pnl, net = replay_live_book(sv, dh + b_eff, L, n_ord, lfn, da0, real0, use_kda=True)
                    rows.append({
                        "day": d, "era": "early_JF" if d < "2025-03-01" else "late_MA",
                        "hour": hr, "is_mid": is_m, "variant": vname, "cfg": cfg, "pnl": pnl, "net": net,
                    })

    LDF = pd.DataFrame(rows)
    daily_l = LDF.groupby(["cfg", "variant", "day"])["pnl"].sum().unstack("variant")

    print("\n=== LIVE 2025 REPLAY SUMMARY (with v2rd bias, K_REAL + K_DA impact) ===")
    for cfg in ["v2_20", "v2_60", "v2rs_60", "v2_180", "v2rs_180"]:
        sub_cfg = daily_l.loc[cfg]
        print(f"\n  [{cfg}]")
        out_rows = []
        for wname, mask in [
            ("early 01-05..02-12", sub_cfg.index < "2025-03-01"),
            ("late 03-15..03-22", (sub_cfg.index >= "2025-03-15") & (sub_cfg.index <= "2025-03-22")),
            ("late_new 03-23+", sub_cfg.index >= "2025-03-23"),
            ("late ALL 03-15+", sub_cfg.index >= "2025-03-15"),
            ("ALL replayable", np.ones(len(sub_cfg), dtype=bool)),
        ]:
            p = sub_cfg.loc[mask]
            if len(p) == 0:
                continue
            for cand, base in [("B_k0", "A_v2rb"), ("C_split", "A_v2rb"), ("C_split", "B_k0"), ("A_noseed", "A_v2rb"), ("C_noseed", "B_k0")]:
                if wname.startswith("early") and "noseed" in cand:
                    continue
                d = p[cand] - p[base]
                out_rows.append({
                    "window": wname, "n": len(p), "comp": f"{cand}-{base}",
                    "cand_k": round(p[cand].sum() / 1e3, 1),
                    "base_k": round(p[base].sum() / 1e3, 1),
                    "diff_k": round(d.sum() / 1e3, 1),
                    "t": round(plain_t(d), 2),
                    "win%": round((d > 0).mean() * 100),
                    "worst_d_k": round(d.min() / 1e3, 1),
                    "best_d_k": round(d.max() / 1e3, 1),
                })
        print(pd.DataFrame(out_rows).to_string(index=False))

    # Print day-by-day late delta for v2rs_180 and v2_20 so we can see exact days!
    print("\n=== LATE LIVE DAY-BY-DAY (v2_20 and v2rs_180, EUR) ===")
    p20 = daily_l.loc["v2_20"].loc[lambda x: x.index >= "2025-03-15"]
    p180 = daily_l.loc["v2rs_180"].loc[lambda x: x.index >= "2025-03-15"]
    comb = pd.DataFrame({
        "A20": p20["A_v2rb"], "B20": p20["B_k0"], "C20": p20["C_split"],
        "B-A_20": p20["B_k0"] - p20["A_v2rb"], "C-A_20": p20["C_split"] - p20["A_v2rb"],
        "A180rs": p180["A_v2rb"], "B180rs": p180["B_k0"], "C180rs": p180["C_split"],
        "B-A_180rs": p180["B_k0"] - p180["A_v2rb"], "C-A_180rs": p180["C_split"] - p180["A_v2rb"],
    })
    print(comb.round(0).to_string())

    # =========================================================================
    # 2. STALE-SEED & RESTART FAILURE MODE SIMULATION (losing v2rb_shat.jsonl)
    # =========================================================================
    print("\n=== STALE-SEED / RESTART FAILURE SIMULATION (losing v2rb_shat.jsonl on day T0) ===")
    # Suppose bot loses v2rb_shat.jsonl on T0 (e.g., 2025-03-15 = 31d gap, or 2025-03-25 = 41d gap, or 2025-04-06 = 53d gap)
    # Seed still ends 2025-02-12 (39 days).
    # On T0 and T0+1: only seed days (age gap..gap+42) exist -> len>=5, returns stale seed EWMA.
    # On T0+2: 1 fresh day (T0, age=2) joins 39 stale seed days!
    seed_days = sorted(seed_s.index.floor("D").unique())
    seed_end = pd.Timestamp("2025-02-12", tz="UTC")
    print(f"Seed ends {seed_end.date()} ({len(seed_days)} days). Weight math when 1 fresh day (age=2d) arrives after a gap:")
    for gap_days in (14, 31, 41, 53, 60, 90):
        # 39 seed days at ages (gap_days+2) .. (gap_days+40)
        seed_ages = np.arange(gap_days + 2, gap_days + 2 + 39, dtype=float)
        # Filter to <= 120d window (bot/_v2rb_core.py line 106: >= D-1 - 120d => age <= 121)
        seed_ages = seed_ages[seed_ages <= 121.0]
        w_seed = float(np.sum(0.5 ** (seed_ages / 10.0)))
        w_fresh1 = float(0.5 ** (2.0 / 10.0))
        w_fresh2 = float(0.5 ** (2.0 / 10.0) + 0.5 ** (3.0 / 10.0))
        share1 = w_fresh1 / (w_fresh1 + w_seed)
        share2 = w_fresh2 / (w_fresh2 + w_seed)
        # Effective single-day shock SD contributed to shift: k * share1 * resid_SD
        # Using historical daily resid SD: all_24h ~ 32, mid_09-15 ~ 51 (computed in part1, also check live)
        sd_all = lrdf["r_all"].std()
        sd_mid = lrdf["r_mid"].std()
        print(f"  gap={gap_days:2d}d (seed_in_120d={len(seed_ages):2d}): 1st fresh day weight={share1*100:5.1f}%, "
              f"first 2 fresh days={share2*100:5.1f}% | 1-day shock SD to shift (k=0.5): "
              f"flat={0.5*share1*sd_all:4.1f} EUR, mid_09-15={0.5*share1*sd_mid:4.1f} EUR | "
              f"P(|1-day shock|>=15): flat={2*stats.norm.sf(15/(0.5*share1*sd_all))*100:4.1f}%, "
              f"mid={2*stats.norm.sf(15/(0.5*share1*sd_mid))*100:4.1f}%")

    # Also test empirical restart simulation across ALL days in 2025-03-15..04-02 where we pretend v2rb_shat.jsonl was lost right before day T0
    # and measure the resulting T0+2 shift shock on A vs C!
    late_days = [d for d, _, _ in replay_days if d >= "2025-03-15"]
    shocks = []
    for i in range(len(late_days) - 2):
        t0_d = late_days[i]
        t2_d = late_days[i + 2]
        # Store = seed + only days >= t0_d (simulating restart that wiped v2rb_shat.jsonl right before t0_d)
        sub_live = live_s[live_s.index >= pd.Timestamp(t0_d, tz="UTC")]
        st_sim = pd.concat([seed_s, sub_live]).sort_index()
        D2 = pd.Timestamp(t2_d, tz="UTC")
        gs2 = sp[sp["delivery_utc"] + pd.Timedelta(hours=1) <= D2 - pd.Timedelta(hours=12)]
        sh_a_sim = core_b.shift(gs2, st_sim, D2, 0.5, 10.0, 5, 15.0) or 0.0
        sh_cm_sim, sh_co_sim, info_sim = split_shift_for_day(gs2, st_sim, D2)
        # Compare to full-store (no restart loss) shift on D2
        sh_a_ok = core_b.shift(gs2, all_s, D2, 0.5, 10.0, 5, 15.0) or 0.0
        sh_cm_ok, sh_co_ok, _ = split_shift_for_day(gs2, all_s, D2)
        shocks.append({
            "wipe_day": t0_d, "hit_day": t2_d,
            "A_sim": sh_a_sim, "A_ok": sh_a_ok, "A_err": abs(sh_a_sim - sh_a_ok),
            "Cm_sim": sh_cm_sim or 0.0, "Cm_ok": sh_cm_ok or 0.0, "Cm_err": abs((sh_cm_sim or 0.0) - (sh_cm_ok or 0.0)),
            "Cm_raw": info_sim["raw_mid"], "A_raw": info_sim["raw_all"],
            "A_cap": abs(info_sim["raw_all"]) >= 15.0, "Cm_cap": abs(info_sim["raw_mid"]) >= 15.0,
        })
    shk_df = pd.DataFrame(shocks)
    print(f"\nEmpirical restart-wipe simulation on {len(shk_df)} late-March/early-April dates (2d post-wipe):")
    print(f"  Mean |shift_wiped - shift_clean|: flat(A)={shk_df['A_err'].mean():.2f} EUR, mid(C)={shk_df['Cm_err'].mean():.2f} EUR")
    print(f"  Max  |raw shift| on D+2:          flat(A)={shk_df['A_raw'].abs().max():.1f} EUR, mid(C)={shk_df['Cm_raw'].abs().max():.1f} EUR")
    print(f"  Cap-hit rate (|raw|>=15) on D+2:  flat(A)={shk_df['A_cap'].mean()*100:.1f}% ({shk_df['A_cap'].sum()}/{len(shk_df)}), "
          f"mid(C)={shk_df['Cm_cap'].mean()*100:.1f}% ({shk_df['Cm_cap'].sum()}/{len(shk_df)})")

    # =========================================================================
    # 3. MULTIPLE-TESTING ADJUSTMENT REFERENCE TABLE
    # =========================================================================
    print("\n=== MULTIPLE-TESTING ADJUSTMENT THRESHOLDS (df=699, alpha=0.05 one-sided) ===")
    for N, desc in [
        (7, "spring_check/test_fixes.py new variants only (excl. deep_dive repeats)"),
        (9, "spring_check/test_fixes.py all non-base variants"),
        (19, "spring_check total (deep_dive + test_fixes unique non-base)"),
        (35, "drift-shift / hourly-drift family (drift_fix + hourly + march_flip + spring_check drift)"),
        (65, "all drift + lag-1/overlay variants across research/"),
        (80, "all S-hat residual/overlay/sizing variants in research/"),
    ]:
        t_bonf = required_t(N, 700, alpha=0.05)
        wc_z = float(np.sqrt(2.0 * np.log(N)))  # sf_harness shrink_delta threshold
        # Exact expected max of N iid standard normals (via numerical integration / approximation)
        p_grid = (np.arange(1, 10000) - 0.5) / 10000.0
        emax = float(np.mean(stats.norm.ppf(p_grid ** (1.0 / N))))
        print(f"  N={N:3d} ({desc:65s}): Bonferroni req_t={t_bonf:.2f} | sf_harness sqrt(2 ln N)={wc_z:.2f} | E[max Z]={emax:.2f}")

    print(f"\nDone Part 2 in {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
