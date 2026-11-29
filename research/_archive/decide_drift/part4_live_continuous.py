"""Part 4: Continuous late-live replay (2025-03-15 through latest settled day, ZERO skipped days including 03-25..03-28)
by inverting exact d_hat on the 4 no-dhat days (03-25..03-28) where bias=0 and n=1,
plus exact Newey-West DM t-stats on ALL live windows and check of `stale-seed` vs `min_recent` / `no_seed`.

Read-only on bot/, runs/, deploy/; writes only to research/decide_drift/.
"""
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
from bot import strategy_v2 as v2  # noqa: E402
from bot import strategy_v2rd as v2rd  # noqa: E402
from bot import strategy_v2rs as v2rs  # noqa: E402
from sf_harness.stats import evaluate_promote_gate  # noqa: E402
from part2_live_and_starvation import (  # noqa: E402
    K_DA,
    K_REAL,
    load_live_data,
    plain_t,
    replay_live_book,
    split_shift_for_day,
)


def main() -> None:
    rounds, sp, seed_s, live_s, all_s, seed_d, live_d, all_d = load_live_data()
    days_all = sorted(rounds.keys())

    # Recover exact d_hat on 03-25..03-28 (no_dhat days, n=1, bias=0):
    # price = d_hat + sgn*(|s0 + shift| - K_REAL * q), where q = min(20, |s0+shift|/(2*K_REAL))
    extra_d = {}
    for d in ["2025-03-25", "2025-03-26", "2025-03-27", "2025-03-28"]:
        if d not in rounds:
            continue
        D = pd.Timestamp(d, tz="UTC")
        gate = D - pd.Timedelta(hours=12)
        gs = sp[sp["delivery_utc"] + pd.Timedelta(hours=1) <= gate]
        sh_a = core_b.shift(gs, all_s, D, 0.5, 10.0, 5, 15.0) or 0.0
        for h in rounds[d]["hours"]:
            t = pd.Timestamp(f"{d} {int(h['hour']):02d}:00", tz="UTC")
            if t not in all_s.index or h.get("price") is None:
                continue
            s_eff = float(all_s.loc[t]) + sh_a
            sg = 1.0 if s_eff > 0 else -1.0
            q = min(20.0, abs(s_eff) / (2 * K_REAL))
            # Check side matches live side
            live_sg = 1.0 if h["side"] == "buy" else -1.0
            if live_sg == sg:
                dh_imp = float(h["price"]) - sg * (abs(s_eff) - K_REAL * q)
                extra_d[t] = dh_imp
    print(f"Recovered exact d_hat on 03-25..03-28: {len(extra_d)} hours (expected 96)")

    all_d_full = pd.concat([all_d, pd.Series(extra_d)]).sort_index()
    all_d_full = all_d_full[~all_d_full.index.duplicated(keep="first")]
    dhat_dict = dict(zip(all_d_full.index, all_d_full.to_numpy(float)))
    sp_da = sp.dropna(subset=["da"])[["delivery_utc", "da"]].copy()

    # Check what bias would have been on 03-25..03-28 too, and build continuous replay
    replay_days = []
    for d in days_all:
        if d < "2025-01-05":
            continue
        r = rounds[d]
        H = pd.DataFrame(r["hours"])
        if len(H) < 20 or "realised" not in H:
            continue
        H["t"] = pd.to_datetime(d + " " + H["hour"].astype(str).str.zfill(2) + ":00", utc=True)
        H = H[H["t"].isin(all_s.index) & H["t"].isin(all_d_full.index) & H["realised"].notna() & H["da"].notna()]
        if len(H) >= 20:
            replay_days.append((d, r, H))

    late_ds = [d for d, _, _ in replay_days if d >= "2025-03-15"]
    print(f"Continuous replayable live days: {len(replay_days)} (early=39, late={len(late_ds)}: {late_ds[0]}..{late_ds[-1]})")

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

        # Clean no-seed (for late)
        st_ns = live_s if d >= "2025-03-01" else seed_s
        sh_a_ns = core_b.shift(gs, st_ns, D, 0.5, 10.0, 5, 15.0) or 0.0
        sh_cm_ns, sh_co_ns, _ = split_shift_for_day(gs, st_ns, D)
        sh_cm_ns, sh_co_ns = sh_cm_ns or 0.0, sh_co_ns or 0.0

        s0_arr = all_s.loc[H["t"]].to_numpy(float)
        dh_arr = all_d_full.loc[H["t"]].to_numpy(float)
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
                    ("v2rs_60", 60.0, 10, v2rs.ladder),
                    ("v2_180", 180.0, 10, v2.ladder),
                    ("v2rs_180", 180.0, 10, v2rs.ladder),
                ]:
                    pnl, net = replay_live_book(sv, dh + b_eff, L, n_ord, lfn, da0, real0, use_kda=True)
                    rows.append({"day": d, "variant": vname, "cfg": cfg, "pnl": pnl})

    LDF = pd.DataFrame(rows)
    daily_l = LDF.groupby(["cfg", "variant", "day"])["pnl"].sum().unstack("variant")

    print("\n=== CONTINUOUS LIVE REPLAY (INCL. 03-25..03-28 & LATEST SETTLED) ===")
    for cfg in ["v2_20", "v2_60", "v2rs_60", "v2_180", "v2rs_180"]:
        sub = daily_l.loc[cfg]
        print(f"\n  [{cfg}]")
        out = []
        for wname, mask in [
            ("early 01-05..02-12", sub.index < "2025-03-01"),
            ("late_old 03-15..03-22", (sub.index >= "2025-03-15") & (sub.index <= "2025-03-22")),
            ("late_new 03-23+", sub.index >= "2025-03-23"),
            ("late ALL 03-15+", sub.index >= "2025-03-15"),
            ("ALL continuous", np.ones(len(sub), dtype=bool)),
        ]:
            p = sub.loc[mask]
            for cand, base in [("B_k0", "A_v2rb"), ("C_split", "A_v2rb"), ("C_split", "B_k0"), ("A_noseed", "A_v2rb"), ("C_noseed", "A_noseed")]:
                if wname.startswith("early") and "noseed" in cand:
                    continue
                d = p[cand] - p[base]
                g = evaluate_promote_gate(p[base].to_numpy(), p[cand].to_numpy(), True, "b", risk_penalty=0.0)
                out.append({
                    "window": wname, "n": len(p), "comp": f"{cand}-{base}",
                    "cand_k": round(p[cand].sum() / 1e3, 1),
                    "base_k": round(p[base].sum() / 1e3, 1),
                    "diff_k": round(d.sum() / 1e3, 1),
                    "t": round(plain_t(d), 2),
                    "nw_t": round(float(g.dm_stat), 2),
                    "win%": round((d > 0).mean() * 100),
                })
        print(pd.DataFrame(out).to_string(index=False))

    # Show 03-25..03-28 specifically
    print("\n=== 03-25..03-28 DETAIL (v2_20 and v2rs_180, EUR) ===")
    p20 = daily_l.loc["v2_20"].loc["2025-03-25":"2025-03-28"]
    p180 = daily_l.loc["v2rs_180"].loc["2025-03-25":"2025-03-28"]
    print(pd.DataFrame({
        "A20": p20["A_v2rb"], "B20": p20["B_k0"], "C20": p20["C_split"],
        "B-A_20": p20["B_k0"] - p20["A_v2rb"], "C-A_20": p20["C_split"] - p20["A_v2rb"],
        "A180rs": p180["A_v2rb"], "B180rs": p180["B_k0"], "C180rs": p180["C_split"],
        "B-A_180rs": p180["B_k0"] - p180["A_v2rb"], "C-A_180rs": p180["C_split"] - p180["A_v2rb"],
    }).round(0).to_string())


if __name__ == "__main__":
    main()
