"""Part 3: Deep forensic checks:
1. Exact live strategy timeline & verification of v2rb shift bug / stale seed gap.
2. Hour-by-hour DA - D_hat drift (is D_hat failing in midday solar hours?).
3. Exact attribution of March night block (19-04 UTC): evening ramp vs deep night vs shift vs lag1 vs spread regime.
4. Historical April-June (2023 & 2024) solar scaling, negative prices, and v2/v2r/v2rb behavior.
5. Check 2025 live DA curves (curves_2025-*.json) for DA_WEIGHTS drift.
6. Check v2r lag-1 (am_mean) & v2rb shift impact across Jan-Mar.
Read-only.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from bot import _v1_core as v1
from bot import _v2_core as core
from bot import _v2r_core as core_r
from bot import _v2rb_core as core_b
from bot import strategy_v2 as sv2
from bot import strategy_v2rd as v2rd
from bot.features import DA_WEIGHTS, PROVIDERS, SPREAD_PER_MW

K_REAL = sv2.K_REAL


def section(t: str) -> None:
    print(f"\n{'=' * 80}\n{t}\n{'=' * 80}")


def load_live_merged() -> tuple[pd.DataFrame, pd.DataFrame]:
    # pnl.jsonl
    by_r = {}
    for l in (ROOT / "runs/live/pnl.jsonl").read_text().splitlines():
        if l.strip():
            r = json.loads(l)
            if not r.get("voided_by"):
                by_r[r["round"]] = r
    by_d = {r["day"]: r for r in sorted(by_r.values(), key=lambda x: (x["day"], x.get("submitted_utc", "")))}

    # bot.jsonl
    brows = [json.loads(l) for l in (ROOT / "runs/live/bot.jsonl").read_text().splitlines() if l.strip()]
    bdf = pd.DataFrame(brows)
    bsub = bdf[bdf.get("revision").notna() & (~bdf.get("dry_run", False).fillna(False))]
    bmap = bsub.drop_duplicates("round", keep="last").set_index("round").to_dict("index")

    # dhat & shat
    dh = {}
    for l in (ROOT / "runs/live/v2rd_dhat.jsonl").read_text().splitlines():
        if l.strip():
            try:
                r = json.loads(l)
                dh[pd.Timestamp(r["delivery_utc"]).tz_convert("UTC")] = (float(r["d_hat"]), r.get("source", "live"), r.get("written_utc", ""))
            except Exception:
                pass
    sh_log = {}
    for l in (ROOT / "runs/live/v2rb_shat.jsonl").read_text().splitlines():
        if l.strip():
            try:
                r = json.loads(l)
                sh_log[pd.Timestamp(r["delivery_utc"]).tz_convert("UTC")] = float(r["s_hat"])
            except Exception:
                pass
    seed = pd.read_parquet(ROOT / "research/drift_fix/shat_v2r_live.parquet")
    seed["delivery_utc"] = pd.to_datetime(seed["delivery_utc"], utc=True)
    seed_dhat = dict(zip(seed["delivery_utc"], seed["d_hat"]))
    seed_shat = dict(zip(seed["delivery_utc"], seed["s_hat"]))

    rows = []
    for day, r in sorted(by_d.items()):
        brow = bmap.get(r["round"], {})
        for h in r["hours"]:
            hh = int(h["hour"])
            t = pd.Timestamp(f"{day} {hh:02d}:00", tz="UTC")
            sgn = 1.0 if h["side"] == "buy" else -1.0
            sp = (h["realised"] - h["da"]) if (h.get("realised") is not None and h.get("da") is not None) else np.nan
            dh_v, dh_src, dh_w = dh.get(t, (np.nan, None, None))
            rows.append({
                "day": day, "hour": hh, "delivery_utc": t,
                "submitted_utc": r.get("submitted_utc"),
                "strat_bot": brow.get("strategy"),
                "strat_pnl": r.get("strategy"),
                "side": h["side"], "sgn": sgn, "price": h["price"], "mw": h["mw"],
                "filled": h["filled"] or 0.0, "da": h["da"], "realised": h["realised"],
                "spread": sp, "pnl": h["pnl"],
                "d_hat_live": dh_v, "d_src": dh_src, "d_written": dh_w,
                "d_hat_seed": seed_dhat.get(t, np.nan),
                "s_hat_log": sh_log.get(t, np.nan),
                "s_hat_seed": seed_shat.get(t, np.nan),
            })
    H = pd.DataFrame(rows)
    H["d_hat"] = H["d_hat_live"].combine_first(H["d_hat_seed"])
    return H, bdf


def main() -> None:
    H, bdf = load_live_merged()

    section("1. DA - D_hat DRIFT BY HOUR BLOCK AND WEEK (IS D_hat BLOWING UP IN SOLAR HOURS?)")
    H["block"] = np.where(H["hour"].isin(range(9, 16)), "09-15_solar",
                 np.where(H["hour"].isin([19, 20, 21, 22, 23, 0, 1, 2, 3, 4]), "19-04_night",
                 np.where(H["hour"].isin([5, 6, 7, 8]), "05-08_morn", "16-18_eve")))
    H["da_err"] = H["da"] - H["d_hat"]
    sub = H.dropna(subset=["d_hat"]).copy()
    sub["period"] = np.where(sub["day"] < "2025-02-01", "2025-01",
                    np.where(sub["day"] < "2025-03-01", "2025-02",
                    np.where(sub["day"] <= "2025-03-14", "2025-03(01-14)", "2025-03(15-22)")))
    piv_da_err = sub.pivot_table(index="period", columns="block", values="da_err", aggfunc="mean")
    piv_da_err["ALL"] = sub.groupby("period")["da_err"].mean()
    piv_da_mean = sub.pivot_table(index="period", columns="block", values="da", aggfunc="mean")
    piv_dh_mean = sub.pivot_table(index="period", columns="block", values="d_hat", aggfunc="mean")
    print("Mean (DA - D_hat) EUR/MWh by period x block:")
    print(piv_da_err.round(2).to_string())
    print("\nMean realised DA price EUR/MWh by period x block:")
    print(piv_da_mean.round(2).to_string())
    print("\nMean predicted D_hat EUR/MWh by period x block:")
    print(piv_dh_mean.round(2).to_string())

    # Daily DA - D_hat in March by block!
    mar = sub[sub["day"] >= "2025-03-01"]
    print("\nDaily March (DA - D_hat) by block + mean DA in solar hours + mean spread in solar hours:")
    dm_err = mar.pivot_table(index="day", columns="block", values="da_err", aggfunc="mean")
    dm_err["sol_DA"] = mar[mar["block"] == "09-15_solar"].groupby("day")["da"].mean()
    dm_err["sol_real"] = mar[mar["block"] == "09-15_solar"].groupby("day")["realised"].mean()
    dm_err["sol_sp"] = mar[mar["block"] == "09-15_solar"].groupby("day")["spread"].mean()
    dm_err["ngt_sp"] = mar[mar["block"] == "19-04_night"].groupby("day")["spread"].mean()
    dm_err["pnl"] = mar.groupby("day")["pnl"].sum()
    print(dm_err.round(1).to_string())

    section("2. LIVE NEGATIVE REALISED PRICES & SOLAR CRASH CHECK")
    neg = H[H["realised"] < 0]
    print(f"Total live hours with realised < 0 EUR/MWh: {len(neg)} (out of {len(H)})")
    if len(neg):
        print("By month & block:")
        print(neg.groupby([neg["day"].str[:7], "block"]).agg(
            n=("realised", "size"), min_real=("realised", "min"), mean_sp=("spread", "mean"),
            buys=("side", lambda s: (s == "buy").sum()), pnl=("pnl", "sum")
        ).round(1).to_string())
        print("\nBy day (days with >=2 negative realised hours):")
        g = neg.groupby("day").agg(n=("realised", "size"), hours=("hour", lambda s: list(s)),
                                   min_real=("realised", "min"), mean_sp=("spread", "mean"),
                                   buys=("side", lambda s: (s == "buy").sum()), pnl=("pnl", "sum"))
        print(g[g["n"] >= 2].round(1).to_string())

    section("3. EXACT v2rb_shat.jsonl & v2rd_dhat.jsonl TIMING / WHAT ACTUALLY RAN 03-04..03-22")
    mar_days = sorted(H[H["day"] >= "2025-03-01"]["day"].unique())
    for d in mar_days:
        g = H[H["day"] == d]
        n_dh = g["d_hat_live"].notna().sum()
        n_sh = g["s_hat_log"].notna().sum()
        src = g["d_src"].dropna().unique().tolist()
        w = g["d_written"].dropna().unique().tolist()
        w0 = w[0] if w else ""
        sb = g["strat_bot"].iloc[0]
        print(f"  {d} sub={g['submitted_utc'].iloc[0]} strat_bot={str(sb):4s} d_hat_live={n_dh:2d} (src={src} w={w0}) s_hat_log={n_sh:2d} pnl={g['pnl'].sum():+8.0f}")

    section("4. NIGHT BLOCK (19-04 UTC) SUB-SPLIT: EVENING RAMP (19-20) VS DEEP NIGHT (21-04) VS EARLY MORNING (00-04)")
    H_v2 = H[H["day"] >= "2025-01-05"].copy()
    H_v2["month_win"] = np.where(H_v2["day"] < "2025-02-01", "Jan(05-31)",
                        np.where(H_v2["day"] < "2025-03-01", "Feb(01-28)",
                        np.where(H_v2["day"] <= "2025-03-14", "Mar(01-14)", "Mar(15-22)")))
    H_v2["sub_ngt"] = np.where(H_v2["hour"].isin([19, 20]), "19-20_eve_ramp",
                      np.where(H_v2["hour"].isin([21, 22, 23]), "21-23_late_eve",
                      np.where(H_v2["hour"].isin([0, 1]), "00-01_midngt",
                      np.where(H_v2["hour"].isin([2, 3, 4]), "02-04_predawn",
                      np.where(H_v2["hour"].isin([5, 6, 7, 8]), "05-08_morn",
                      np.where(H_v2["hour"].isin(range(9, 16)), "09-15_solar", "16-18_aft_ramp"))))))
    H_v2["wrong_fill"] = np.where((H_v2["filled"] > 0) & (H_v2["sgn"] * H_v2["spread"] < 0), H_v2["filled"], 0.0)
    g = H_v2.groupby(["month_win", "sub_ngt"])
    tbl = pd.DataFrame({
        "n": g.size(), "pnl": g["pnl"].sum(),
        "fill%": g["filled"].sum() / g["mw"].sum() * 100,
        "wrong%": g["wrong_fill"].sum() / g["filled"].sum().clip(lower=1e-9) * 100,
        "buy%": (H_v2["side"] == "buy").groupby([H_v2["month_win"], H_v2["sub_ngt"]]).mean() * 100,
        "sp_mean": g["spread"].mean(),
        "sp_neg%": (H_v2["spread"] < 0).groupby([H_v2["month_win"], H_v2["sub_ngt"]]).mean() * 100,
    })
    print(tbl.round(1).to_string())

    # Check whether night block trades are correlated with day-level lag1 / shift
    # For March 01-14 AND March 01-22: correlate hourly PnL in 19-04 vs side vs am_mean
    hist_sp = v1.history_spreads()
    live_sp = H[["delivery_utc", "spread"]].dropna()
    full_sp = pd.concat([hist_sp, live_sp], ignore_index=True).drop_duplicates("delivery_utc", keep="last").sort_values("delivery_utc")
    ams = {}
    for d in sorted(H_v2["day"].unique()):
        dts = pd.Timestamp(d, tz="UTC")
        gs = full_sp[full_sp["delivery_utc"] + pd.Timedelta(hours=1) <= dts - pd.Timedelta(hours=12)]
        ams[d] = core_r.lag1_features(gs, pd.Series([dts]))["recent_y12"].iloc[0]
    H_v2["am_mean"] = H_v2["day"].map(ams)
    # Since v2r adds gamma1 * am_mean (~0.16 * am_mean) to EVERY hour uniformly!
    print("\nLag-1 (D-1 00-11 UTC spread) autocorrelation in live data:")
    d_sp = H_v2.groupby("day").agg(
        sp_all=("spread", "mean"),
        sp_sol=("spread", lambda s: s[H_v2.loc[s.index, "hour"].isin(range(9, 16))].mean()),
        sp_ngt=("spread", lambda s: s[H_v2.loc[s.index, "hour"].isin([19, 20, 21, 22, 23, 0, 1, 2, 3, 4])].mean()),
        am=("am_mean", "first"),
        pnl=("pnl", "sum"),
        buys=("side", lambda s: (s == "buy").sum()),
    )
    for lab, s in [("Jan 05-31", d_sp.loc["2025-01-05":"2025-01-31"]),
                   ("Feb 01-28", d_sp.loc["2025-02-01":"2025-02-28"]),
                   ("Mar 01-14", d_sp.loc["2025-03-01":"2025-03-14"]),
                   ("Mar 01-22", d_sp.loc["2025-03-01":"2025-03-22"]),
                   ("v2r+ (02-22..03-22)", d_sp.loc["2025-02-22":"2025-03-22"])]:
        c_all = s["am"].corr(s["sp_all"])
        c_sol = s["am"].corr(s["sp_sol"])
        c_ngt = s["am"].corr(s["sp_ngt"])
        c_buys = s["am"].corr(s["buys"])
        print(f"  {lab:22s} (n={len(s):2d}): corr(am_D-1, sp_all)={c_all:+.2f}, sp_sol={c_sol:+.2f}, sp_ngt={c_ngt:+.2f} | corr(am_D-1, n_buys)={c_buys:+.2f}")

    section("5. HISTORICAL APRIL-JUNE (2023 & 2024): NEGATIVE PRICES, SOLAR ERRORS, AND v2/v2r/v2rb SENSITIVITY")
    hf = core.history_frame().dropna(subset=["spread_eur_mwh"]).copy()
    hf["d_solar"] = hf["solar_mw"] - hf["solar_da"]
    hf["d_wind"] = hf["wind_mw"] - hf["wind_da"]
    hf["d_load"] = hf["demand_mw"] - hf["load_da"]
    hf["d_thermal"] = hf["thermal_available_mw"] - hf["thermal_announced_mw"]
    hf["hour"] = hf.index.hour
    hf["month"] = hf.index.month
    hf["year"] = hf.index.year

    # Check negative realised prices & solar-driven extremes in history by month
    mid_h = hf[hf["hour"].isin(range(9, 16))]
    g = mid_h.groupby("month")
    ht = pd.DataFrame({
        "da_mean": g["day_ahead_price_eur_mwh"].mean(),
        "da_neg%": (mid_h["day_ahead_price_eur_mwh"] < 0).groupby(mid_h["month"]).mean() * 100,
        "real_neg%": (mid_h["realised_price_eur_mwh"] < 0).groupby(mid_h["month"]).mean() * 100,
        "sp_mean": g["spread_eur_mwh"].mean(),
        "sp_sd": g["spread_eur_mwh"].std(),
        "sp_p05": g["spread_eur_mwh"].quantile(0.05),
        "sp_p95": g["spread_eur_mwh"].quantile(0.95),
        "d_sol_sd": g["d_solar"].std(),
        "d_sol_p95": g["d_solar"].quantile(0.95),
        "d_wind_sd": g["d_wind"].std(),
        "var_share_sol%": (g["d_solar"].var() * 0.0195**2) / g["spread_eur_mwh"].var() * 100,
        "var_share_wind%": (g["d_wind"].var() * 0.0191**2) / g["spread_eur_mwh"].var() * 100,
    })
    print("History 2023-2024 midday (09-15 UTC) by calendar month:")
    print(ht.round(1).to_string())

    # Check how solar_rev, solar_disp, solar_p_vs_da scale with solar_installed_mw across 2023 vs 2024 Apr-Jun
    # AND check what happens to the frozen v2 model's solar prediction if solar_installed_mw increases by +30% (2025 spring vs hist mean)
    t_end = int(core.training_arrays()["t"].max()) + 1
    m_ext = core.fitted(t_end, True, sv2.LAM)
    # Take 2024 Apr-Jun rows, compute actual model predictions vs counterfactual with solar scaled by 1.30x (simulating 2025 capacity growth!)
    aj24 = hf[(hf["year"] == 2024) & (hf["month"].isin([4, 5, 6]))].reset_index().copy()
    days_aj = aj24["delivery_utc"].dt.floor("D")
    rec_aj = v1.recent_spreads(v1.history_spreads(), days_aj)
    aj24 = aj24.merge(rec_aj, on="delivery_utc", how="left")
    s_orig, d_orig = core.predict(m_ext, aj24)

    # Scale ALL solar MW quantities (installed + all 4 providers + solar_da + solar_rev) by 1.25x (2025 Q2 vs 2024 Q2: ~18.5GW/15.3GW ≈ 1.21x; vs hist mean 14.36GW ≈ 1.29x)
    aj_scaled = aj24.copy()
    scale_fac = 1.25
    for c in [c for c in aj_scaled.columns if c.startswith("solar_")]:
        aj_scaled[c] = aj_scaled[c] * scale_fac
    s_sc, d_sc = core.predict(m_ext, aj_scaled)

    # Compare midday 09-15 UTC predictions: s_orig vs s_sc and d_orig vs d_sc!
    is_mid = aj24["hour"].isin(range(9, 16)).to_numpy()
    is_ngt = aj24["hour"].isin([19, 20, 21, 22, 23, 0, 1, 2, 3, 4]).to_numpy()
    print(f"\nStress test: scaling 2024 Apr-Jun solar fleet + output by {scale_fac:.2f}x (15.3 GW -> 19.1 GW) with frozen live v2 model:")
    print(f"  Midday 09-15: mean s_hat {s_orig[is_mid].mean():+.2f} -> {s_sc[is_mid].mean():+.2f} (diff {(s_sc[is_mid]-s_orig[is_mid]).mean():+.2f}, sd diff {(s_sc[is_mid]-s_orig[is_mid]).std():.2f}, max |diff| {np.abs(s_sc[is_mid]-s_orig[is_mid]).max():.2f})")
    print(f"  Midday 09-15: mean d_hat {d_orig[is_mid].mean():+.2f} -> {d_sc[is_mid].mean():+.2f} (diff {(d_sc[is_mid]-d_orig[is_mid]).mean():+.2f}, max |diff| {np.abs(d_sc[is_mid]-d_orig[is_mid]).max():.2f})")
    print(f"  Night  19-04: mean s_hat {s_orig[is_ngt].mean():+.2f} -> {s_sc[is_ngt].mean():+.2f} (diff {(s_sc[is_ngt]-s_orig[is_ngt]).mean():+.2f})")
    # Also check: what happens if solar_cf hits 0.8+ on sunny days? Check margin & rl shifts!
    rl_orig = (aj24[[f"load_{p}" for p in PROVIDERS]].mean(axis=1) - aj24[[f"solar_{p}" for p in PROVIDERS]].mean(axis=1) - aj24[[f"wind_{p}" for p in PROVIDERS]].mean(axis=1)) / 1000.0
    rl_sc = (aj_scaled[[f"load_{p}" for p in PROVIDERS]].mean(axis=1) - aj_scaled[[f"solar_{p}" for p in PROVIDERS]].mean(axis=1) - aj_scaled[[f"wind_{p}" for p in PROVIDERS]].mean(axis=1)) / 1000.0
    m_orig = aj24["thermal_announced_mw"] / 1000.0 - rl_orig
    m_sc = aj_scaled["thermal_announced_mw"] / 1000.0 - rl_sc
    print(f"  Midday 09-15: mean RL {rl_orig[is_mid].mean():.2f} -> {rl_sc[is_mid].mean():.2f} GW (min {rl_orig[is_mid].min():.2f} -> {rl_sc[is_mid].min():.2f} GW)")
    print(f"  Midday 09-15: mean margin {m_orig[is_mid].mean():.2f} -> {m_sc[is_mid].mean():.2f} GW (max {m_orig[is_mid].max():.2f} -> {m_sc[is_mid].max():.2f} GW)")
    # Check what happens to the quadratic margin2 term (+0.42 * margin^2 / 10)!!
    m2_diff = (np.clip(m_sc[is_mid], -40, 40)**2 - np.clip(m_orig[is_mid], -40, 40)**2) / 10.0 * 0.420
    m1_diff = (m_sc[is_mid] - m_orig[is_mid]) * (-1.394)
    rl_diff = (rl_sc[is_mid] - rl_orig[is_mid]) * 0.537
    print(f"  Midday final-ridge margin+margin2+rl shift from +25% solar: margin={m1_diff.mean():+.2f}, margin2={m2_diff.mean():+.2f}, rl={rl_diff.mean():+.2f}, net={(m1_diff+m2_diff+rl_diff).mean():+.2f} EUR/MWh (p95={np.quantile(m1_diff+m2_diff+rl_diff, 0.95):+.2f})")

    # ALSO check if actual solar forecast error scales linearly with capacity (1.25x):
    # What is the solar bias & error variance in 2024 Apr-Jun?
    # Check s_struct solar piece vs actual solar error in 2024 Apr-Jun!
    I_aj = core.imbalance_features(core.with_da_view(aj24), list(core.EXTRA_COLS)).reindex(columns=m_ext["I_names"]).to_numpy()
    e_sol_hat = v1.ridge_predict(m_ext["imb"][0], I_aj) * 1000.0  # MW
    s_sol_hat = m_ext["c"][1] * e_sol_hat / 1000.0
    s_sol_act = SPREAD_PER_MW["solar"] * aj24["d_solar"].to_numpy()
    print(f"\n  2024 Apr-Jun midday solar model diagnostics:")
    print(f"    predicted solar imbalance mean={e_sol_hat[is_mid].mean():+.0f} MW, actual={aj24['d_solar'].to_numpy()[is_mid].mean():+.0f} MW")
    print(f"    predicted s_solar mean={s_sol_hat[is_mid].mean():+.2f} sd={s_sol_hat[is_mid].std():.2f} | actual c_solar mean={s_sol_act[is_mid].mean():+.2f} sd={s_sol_act[is_mid].std():.2f}")
    print(f"    corr(s_sol_hat, s_sol_act)={np.corrcoef(s_sol_hat[is_mid], s_sol_act[is_mid])[0,1]:.3f}, R2={1 - np.var(s_sol_act[is_mid]-s_sol_hat[is_mid])/np.var(s_sol_act[is_mid]):.4f}")

    section("6. CHECK LIVE 2025 DA CURVES FOR DA_WEIGHTS DRIFT (Jan 1 - Feb 6)")
    cache = ROOT / "research/scripts/live_impact/cache"
    outl_l = []
    for f in sorted(cache.glob("data_*.json")):
        outl_l.append(pd.DataFrame(json.loads(f.read_text())["outlook"]))
    lo = pd.concat(outl_l).drop_duplicates("delivery_start", keep="last")
    lo["delivery_utc"] = pd.to_datetime(lo["delivery_start"], utc=True)
    lo = lo.set_index("delivery_utc").sort_index()
    # Read curves_2025-*.json supply bid <= 0 EUR vs solar+wind providers
    c_rows = []
    for cf in sorted(cache.glob("curves_2025-*.json")):
        cd = json.loads(cf.read_text())
        for p in cd.get("products", []):
            t = pd.Timestamp(p["delivery_start"]).tz_convert("UTC")
            sup = p.get("supply", [])
            # volume offered at price <= 0
            ren_mw = max((pt["cumulative_volume_mw"] for pt in sup if pt["price_eur_mwh"] <= 0.01), default=0.0)
            c_rows.append({"delivery_utc": t, "ren_mw": ren_mw})
    if c_rows:
        cdf = pd.DataFrame(c_rows).drop_duplicates("delivery_utc").set_index("delivery_utc").join(lo, how="inner")
        X = cdf[[f"solar_{p}" for p in PROVIDERS] + [f"wind_{p}" for p in PROVIDERS]].to_numpy()
        y = cdf["ren_mw"].to_numpy()
        w, *_ = np.linalg.lstsq(X, y, rcond=None)
        pred = X @ w
        rmse = np.sqrt(np.mean((y - pred) ** 2))
        # Compare with frozen DA_WEIGHTS
        w_froz = np.array(list(DA_WEIGHTS["solar"]) + list(DA_WEIGHTS["wind"]))
        rmse_froz = np.sqrt(np.mean((y - X @ w_froz) ** 2))
        print(f"Live 2025 DA curves ({len(cdf)} hours, {cdf.index.min().date()}..{cdf.index.max().date()}):")
        print(f"  Refit solar weights: {np.round(w[:4], 4)} (sum={w[:4].sum():.4f}) vs frozen {DA_WEIGHTS['solar']}")
        print(f"  Refit wind  weights: {np.round(w[4:], 4)} (sum={w[4:].sum():.4f}) vs frozen {DA_WEIGHTS['wind']}")
        print(f"  RMSE refit={rmse:.1f} MW vs frozen={rmse_froz:.1f} MW")


if __name__ == "__main__":
    main()
