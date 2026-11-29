#!/usr/bin/env python3
"""Focused verification of Two-Sided Fair-Value Market Maker (v3_mm) across:
- Signal source: s_v2rb vs s_r120 vs s_ens vs s_blend_v2_ens
- Half-spread (m) and ladder span, night ON vs OFF
- Exact paired t-stat, ex-top-5, monthly +/- vs LIVE_v2rs_q60 at ALL THREE k_RT in {0.0087, 0.02, 0.028}
- 180 MW stress across M in {1.0, 1.7, 2.5}
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path("/home/padak/second-foundation-quant")
sys.path.insert(0, str(ROOT / "research/v3_proto"))
import run_proto as rp


def main() -> None:
    df = rp.load_live_df()
    v2p = rp.compute_frozen_v2_preds(df)
    v3p = rp.walk_forward_v3(df)
    df = df.merge(v2p, on="delivery_utc").merge(v3p, on="delivery_utc")
    df["s_blend"] = 0.5 * df["s_v2rb"] + 0.5 * df["s_ens"]
    df["s_uncrowded"] = df["s_ens"] - 0.5 * df["s_v2rb"]
    df["s_uncrowded35"] = df["s_ens"] - 0.35 * df["s_v2rb"]
    # Also add per-UTC-hour 14-day DA - d_live bias (strictly causal t_end <= gate!)
    df60 = df[df["day"] >= "2025-07-31"].copy().reset_index(drop=True)

    curves = {}
    for cf in sorted(rp.CURVES_DIR.glob("curves_*.json")):
        day = cf.stem.replace("curves_", "")
        if day < "2025-07-31":
            continue
        import json
        raw = json.loads(cf.read_text())
        for pr in raw.get("products") or []:
            t = pd.Timestamp(pr["delivery_start"]).tz_convert("UTC")
            curves[t] = (
                np.asarray(pr["price_eur_mwh"], dtype=float),
                np.asarray(pr["cumulative_supply_mw"], dtype=float),
                np.asarray(pr["cumulative_demand_mw"], dtype=float),
            )
    df60 = df60[df60["delivery_utc"].isin(curves)].reset_index(drop=True)

    # Check d_live vs d_cal RMSE against actual DA!
    print(f"DA RMSE (412d): d_cal={np.sqrt(np.mean((df60['da']-df60['d_cal'])**2)):.2f} EUR | "
          f"d_live={np.sqrt(np.mean((df60['da']-df60['d_live'])**2)):.2f} EUR | "
          f"bias d_cal={(df60['da']-df60['d_cal']).mean():+.2f} | bias d_live={(df60['da']-df60['d_live']).mean():+.2f}")

    # Causal 14-day per-hour bias on d_live (HB14!)
    df_all = df[["delivery_utc", "day", "hour", "da", "d_live"]].copy()
    df_all["err"] = df_all["da"] - df_all["d_live"]
    t_end_all = df_all["delivery_utc"].dt.as_unit("ns").astype("int64").to_numpy() + int(3600 * 1e9)
    hr_all = df_all["hour"].to_numpy()
    err_all = df_all["err"].to_numpy()
    hb_map = {}
    for d in sorted(df60["day"].unique()):
        gate_ns = int((pd.Timestamp(d, tz="UTC") - pd.Timedelta(hours=12)).value)
        lo_ns = gate_ns - int(14 * 86400 * 1e9)
        m = (t_end_all <= gate_ns) & (t_end_all >= lo_ns) & np.isfinite(err_all)
        for h in range(24):
            mh = m & (hr_all == h)
            hb_map[(d, h)] = float(err_all[mh].mean()) if mh.sum() >= 3 else 0.0
    df60["d_live_hb14"] = df60["d_live"] + [hb_map[(d, h)] for d, h in zip(df60["day"], df60["hour"])]
    print(f"DA RMSE d_live_hb14={np.sqrt(np.mean((df60['da']-df60['d_live_hb14'])**2)):.2f} EUR | bias={(df60['da']-df60['d_live_hb14']).mean():+.2f}")

    ok = df60["s_v2rb"].notna() & df60["resid"].notna()
    b_res = np.cov(df60.loc[ok, "s_v2rb"], df60.loc[ok, "resid"])[0, 1] / np.var(df60.loc[ok, "s_v2rb"])
    crowd_drag_60 = b_res * df60["s_v2rb"].to_numpy()

    cands = [
        ("LIVE_v2rs_q60",       lambda r: [] if r.hour < 6 else rp.make_ladder_v2rs(r.s_v2rb, r.d_cal, 60.0)),
        ("v2rb_mm12_24h",       lambda r: rp.make_twoside_mm(r.s_v2rb, r.d_cal, 180.0, 12.0, 50.0)),
        ("v2rb_mm12_nonight",   lambda r: [] if r.hour < 6 else rp.make_twoside_mm(r.s_v2rb, r.d_cal, 180.0, 12.0, 50.0)),
        ("v3ens_mm12_24h",      lambda r: rp.make_twoside_mm(r.s_ens, r.d_live, 180.0, 12.0, 50.0)),
        ("v3ens_mm12_nonight",  lambda r: [] if r.hour < 6 else rp.make_twoside_mm(r.s_ens, r.d_live, 180.0, 12.0, 50.0)),
        ("v3ens_mm12_hb14",     lambda r: rp.make_twoside_mm(r.s_ens, r.d_live_hb14, 180.0, 12.0, 50.0)),
        ("v3r120_mm12_24h",     lambda r: rp.make_twoside_mm(r.s_r120, r.d_live_hb14, 180.0, 12.0, 50.0)),
        ("v3r120_mm16_24h",     lambda r: rp.make_twoside_mm(r.s_r120, r.d_live_hb14, 180.0, 16.0, 55.0)),
        ("v3ens_mm16_24h",      lambda r: rp.make_twoside_mm(r.s_ens, r.d_live_hb14, 180.0, 16.0, 55.0)),
        ("v3ens_mm20_24h",      lambda r: rp.make_twoside_mm(r.s_ens, r.d_live_hb14, 180.0, 20.0, 60.0)),
        ("v3blend_mm12_24h",    lambda r: rp.make_twoside_mm(r.s_blend, r.d_live_hb14, 180.0, 12.0, 50.0)),
        ("v3blend_mm16_24h",    lambda r: rp.make_twoside_mm(r.s_blend, r.d_live_hb14, 180.0, 16.0, 55.0)),
        ("v3_uncr50_mm10_hb14", lambda r: rp.make_twoside_mm(r.s_uncrowded, r.d_live_hb14, 180.0, 10.0, 45.0)),
        ("v3_uncr50_mm12_hb14", lambda r: rp.make_twoside_mm(r.s_uncrowded, r.d_live_hb14, 180.0, 12.0, 50.0)),
        ("v3_uncr35_mm12_hb14", lambda r: rp.make_twoside_mm(r.s_uncrowded35, r.d_live_hb14, 180.0, 12.0, 50.0)),
        ("v3_uncr50_mm10_noni", lambda r: [] if r.hour < 6 else rp.make_twoside_mm(r.s_uncrowded, r.d_live_hb14, 180.0, 10.0, 45.0)),
    ]

    rt_arr = df60["rt"].to_numpy()
    own_act_arr = df60["own_mw"].fillna(0.0).to_numpy()
    days_idx = df60["day"]

    # First evaluate all at M=1.0 across all 3 k_RT + paired stats vs LIVE_v2rs_q60!
    print("\n================ 180 MW (M=1.0, 412 LIVE DAYS) — ALL 3 k_RT + PAIRED STATS vs LIVE_v2rs_q60 ================")
    res_m1: dict[tuple[str, float], pd.Series] = {}
    avg_abs_mw: dict[str, float] = {}
    for name, fn in cands:
        nets = np.zeros(len(df60))
        cps = np.zeros(len(df60))
        for i, r in enumerate(df60.itertuples(index=False)):
            px, sup, dem = curves[r.delivery_utc]
            net, cp = rp.clear_orders_on_curve(px, sup, dem, fn(r), own_act_arr[i])
            nets[i] = net; cps[i] = cp
        avg_abs_mw[name] = float(np.abs(nets).mean())
        for kr in (0.0087, 0.02, 0.028):
            pnl_h = nets * (rt_arr - kr * (nets - own_act_arr) - cps)
            res_m1[(name, kr)] = pd.Series(pnl_h, index=days_idx).groupby(level=0).sum()

    base2 = res_m1[("LIVE_v2rs_q60", 0.02)]
    print(f"{'Candidate':20s} | {'Avg|MW|':>7s} | {'k0087':>7s} {'k020':>7s} {'k028':>7s} | {'2025':>7s} {'2026':>7s} | {'ΔvsQ60':>7s} {'t':>5s} {'ex5':>7s} {'Mo+/-':>6s} {'Shrp':>5s} {'MaxDD':>7s}")
    for name, _ in cands:
        s = res_m1[(name, 0.02)]
        s25 = s[s.index < "2026-01-01"]
        s26 = s[s.index >= "2026-01-01"]
        diff = s - base2
        tstat = diff.mean() / (diff.std() / np.sqrt(len(diff)) + 1e-9)
        ex5 = diff.sort_values().iloc[:-5].mean()
        mo = diff.groupby(diff.index.str[:7]).sum()
        sh = s.mean() / (s.std() + 1e-9) * np.sqrt(365)
        cum = s.cumsum()
        dd = (cum - cum.cummax().clip(lower=0)).min()
        print(f"{name:20s} | {avg_abs_mw[name]:7.1f} | {res_m1[(name,0.0087)].mean():+7,.0f} {s.mean():+7,.0f} {res_m1[(name,0.028)].mean():+7,.0f} | "
              f"{s25.mean():+7,.0f} {s26.mean():+7,.0f} | {diff.mean():+7,.0f} {tstat:+5.2f} {ex5:+7,.0f} {int((mo>0).sum()):2d}+/{int((mo<0).sum()):2d}- {sh:5.2f} {dd/1e3:+6.0f}k")

    # Stress test top 6 across M=1.0, 1.7, 2.5 at k_RT=0.02 and k_RT=0.028
    print("\n================ 180 MW CROWD-SCALING STRESS (kr=0.02 / kr=0.028) ================")
    top_names = ["LIVE_v2rs_q60", "v2rb_mm12_24h", "v3ens_mm12_hb14", "v3ens_mm16_24h", "v3_uncr35_mm12_hb14", "v3_uncr50_mm10_hb14", "v3_uncr50_mm12_hb14", "v3_uncr50_mm10_noni"]
    cmap = dict(cands)
    print(f"{'Candidate':20s} | {'M=1.0 (k02/k28)':>17s} | {'M=1.7 (k02/k28)':>17s} | {'M=2.5 (k02/k28)':>17s}")
    for name in top_names:
        fn = cmap[name]
        parts = []
        for mult in (1.0, 1.7, 2.5):
            d_da = -0.30 * (mult - 1.0) * crowd_drag_60
            d_rt = +0.70 * (mult - 1.0) * crowd_drag_60
            nets = np.zeros(len(df60)); cps = np.zeros(len(df60))
            for i, r in enumerate(df60.itertuples(index=False)):
                px, sup, dem = curves[r.delivery_utc]
                net, cp = rp.clear_orders_on_curve(px + d_da[i], sup, dem, fn(r), own_act_arr[i])
                nets[i] = net; cps[i] = cp
            p02 = pd.Series(nets * (rt_arr + d_rt - 0.02 * (nets - own_act_arr) - cps), index=days_idx).groupby(level=0).sum().mean()
            p28 = pd.Series(nets * (rt_arr + d_rt - 0.028 * (nets - own_act_arr) - cps), index=days_idx).groupby(level=0).sum().mean()
            parts.append(f"{p02:+7,.0f} / {p28:+7,.0f}")
        print(f"{name:20s} | " + " | ".join(parts))


if __name__ == "__main__":
    main()
