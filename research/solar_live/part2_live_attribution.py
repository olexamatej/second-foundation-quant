"""Part 2: Live strategy timeline, midday (09-15) & night (19-04) drift attribution,
tail-day forensics, and 20/60/180 MW scaling risk. Read-only.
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

K_REAL = sv2.K_REAL  # 0.0195


def section(title: str) -> None:
    print(f"\n{'=' * 80}\n{title}\n{'=' * 80}")


def load_bot_log() -> pd.DataFrame:
    rows = []
    for line in (ROOT / "runs/live/bot.jsonl").read_text().splitlines():
        if line.strip():
            rows.append(json.loads(line))
    df = pd.DataFrame(rows)
    return df


def load_pnl_hourly() -> tuple[pd.DataFrame, pd.DataFrame]:
    # Follow bot/pnl_watch / live_replay: skip voided_by, last round per day wins
    by_round = {}
    for line in (ROOT / "runs/live/pnl.jsonl").read_text().splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        if r.get("voided_by"):
            continue
        by_round[r["round"]] = r
    by_day = {}
    for r in sorted(by_round.values(), key=lambda x: (x["day"], x.get("submitted_utc", ""))):
        by_day[r["day"]] = r

    # Attach exact strategy name from bot.jsonl
    bot_df = load_bot_log()
    bot_sub = bot_df[bot_df.get("revision").notna() & (~bot_df.get("dry_run", False).fillna(False))]
    bot_by_round = bot_sub.drop_duplicates("round", keep="last").set_index("round").to_dict("index")

    d_rows, h_rows = [], []
    for day, r in sorted(by_day.items()):
        brow = bot_by_round.get(r["round"], {})
        strat = brow.get("strategy")
        if not strat or pd.isna(strat):
            # infer from timestamp as in fills.py
            t = r.get("submitted_utc", "")[11:19]
            if r["strategy"] == "v0":
                strat = "v0"
            elif t < "20:20:30":
                strat = "v2"
            elif t < "20:30:30":
                strat = "v2r"
            elif t < "20:35:00":
                strat = "v2rd"
            else:
                strat = "v2rb"
        d_rows.append({
            "day": day, "round": r["round"], "submitted_utc": r.get("submitted_utc"),
            "strat_pnl": r.get("strategy"), "strat_bot": brow.get("strategy"),
            "strat_eff": strat, "feeds": brow.get("feeds"), "error": brow.get("error", ""),
            "pnl_eur": r["pnl_eur"], "traded_mwh": r["traded_mwh"],
            "hit_rate": r["hit_rate"], "fill_rate": r["fill_rate"], "n_orders": r["n_orders"],
        })
        for h in r["hours"]:
            hh = int(h["hour"])
            sgn = 1.0 if h["side"] == "buy" else -1.0
            sp = (h["realised"] - h["da"]) if (h.get("realised") is not None and h.get("da") is not None) else np.nan
            h_rows.append({
                "day": day, "hour": hh,
                "delivery_utc": pd.Timestamp(f"{day} {hh:02d}:00", tz="UTC"),
                "strat_eff": strat, "submitted_utc": r.get("submitted_utc"),
                "side": h["side"], "sgn": sgn, "price": h["price"],
                "mw": h["mw"], "filled": h["filled"] or 0.0,
                "da": h["da"], "realised": h["realised"], "spread": sp, "pnl": h["pnl"],
            })
    return pd.DataFrame(d_rows), pd.DataFrame(h_rows)


def load_dhat_shat() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    # v2rd_dhat.jsonl
    dh = {}
    for line in (ROOT / "runs/live/v2rd_dhat.jsonl").read_text().splitlines():
        if not line.strip():
            continue
        try:
            r = json.loads(line)
            t = pd.Timestamp(r["delivery_utc"]).tz_convert("UTC")
            dh[t] = {"delivery_utc": t, "d_hat_live": float(r["d_hat"]), "d_src": r.get("source", "live")}
        except Exception:
            continue
    dhat_df = pd.DataFrame(dh.values()).sort_values("delivery_utc")

    # v2rb_shat.jsonl
    sh = {}
    for line in (ROOT / "runs/live/v2rb_shat.jsonl").read_text().splitlines():
        if not line.strip():
            continue
        try:
            r = json.loads(line)
            t = pd.Timestamp(r["delivery_utc"]).tz_convert("UTC")
            sh[t] = {"delivery_utc": t, "s_hat_v2rb_log": float(r["s_hat"])}
        except Exception:
            continue
    shat_log_df = pd.DataFrame(sh.values()).sort_values("delivery_utc")

    # seed parquet (2025-01-01..02-12)
    seed_df = pd.read_parquet(ROOT / "research/drift_fix/shat_v2r_live.parquet")
    seed_df["delivery_utc"] = pd.to_datetime(seed_df["delivery_utc"], utc=True)
    seed_df = seed_df.rename(columns={"s_hat": "s_hat_seed", "d_hat": "d_hat_seed"})
    return dhat_df, shat_log_df, seed_df


def main() -> None:
    daily, H = load_pnl_hourly()
    dhat_df, shat_log_df, seed_df = load_dhat_shat()

    section("1. LIVE TIMELINE & STRATEGY DEPLOYMENT")
    print(f"Settled rounds in pnl.jsonl: {len(daily)} ({daily['day'].min()} -> {daily['day'].max()}), total PnL={daily['pnl_eur'].sum():,.1f} EUR")
    print("Rounds by strat_eff:")
    print(daily.groupby("strat_eff").agg(
        n_days=("day", "count"), first=("day", "min"), last=("day", "max"),
        pnl=("pnl_eur", "sum"), mean_pnl=("pnl_eur", "mean"), fill=("fill_rate", "mean"),
    ).round(2).to_string())

    print("\nRecent bot.jsonl rows (from 2025-02-25 onward):")
    bdf = load_bot_log()
    print(bdf[bdf["day"] >= "2025-02-25"][["day", "utc", "strategy", "feeds", "n_orders", "net_mw", "revision", "error"]].to_string(index=False))

    # Merge d_hat, s_hat seed, s_hat log onto H
    H = H.merge(dhat_df, on="delivery_utc", how="left")
    H = H.merge(shat_log_df, on="delivery_utc", how="left")
    H = H.merge(seed_df[["delivery_utc", "s_hat_seed", "d_hat_seed"]], on="delivery_utc", how="left")
    H["d_hat_any"] = H["d_hat_live"].combine_first(H["d_hat_seed"])

    # Compute exact v2rd bias and v2rb shift for EVERY live day!
    # Build full spreads table (history + live)
    hist_sp = v1.history_spreads()
    live_sp = H[["delivery_utc", "spread", "da"]].dropna(subset=["spread"])
    full_sp = pd.concat([hist_sp.assign(da=np.nan), live_sp], ignore_index=True).drop_duplicates("delivery_utc", keep="last").sort_values("delivery_utc")

    # Build dhat dict from v2rd_dhat.jsonl
    dhat_dict = dict(zip(dhat_df["delivery_utc"], dhat_df["d_hat_live"]))
    # Build shat store exactly as _v2rb_core.store() does: seed + v2rb_shat.jsonl
    shat_seed_s = pd.Series(seed_df["s_hat_seed"].to_numpy(), index=pd.DatetimeIndex(seed_df["delivery_utc"]))
    shat_log_s = pd.Series(shat_log_df["s_hat_v2rb_log"].to_numpy(), index=pd.DatetimeIndex(shat_log_df["delivery_utc"]))
    shat_store = pd.concat([shat_seed_s[~shat_seed_s.index.isin(shat_log_s.index)], shat_log_s]).sort_index()

    # Also check what dates are in shat_store!
    print(f"\nshat_store coverage (seed + v2rb_shat.jsonl): {len(shat_store)} hours")
    shat_days = sorted(shat_store.index.strftime("%Y-%m-%d").unique())
    print(f"  distinct days ({len(shat_days)}): {shat_days[:3]} ... {shat_days[-10:]}")
    dhat_days = sorted(dhat_df["delivery_utc"].dt.strftime("%Y-%m-%d").unique())
    print(f"v2rd_dhat.jsonl coverage: {len(dhat_df)} hours across {len(dhat_days)} days: {dhat_days[:3]} ... {dhat_days[-10:]}")

    # Compute per-day: v2rd bias, v2rb shift (using EXACT live shat_store!), am_mean (recent_y12)
    day_meta = []
    for day in sorted(H["day"].unique()):
        dts = pd.Timestamp(day, tz="UTC")
        gate = dts - pd.Timedelta(hours=12)
        gs = full_sp[full_sp["delivery_utc"] + pd.Timedelta(hours=1) <= gate]
        b, nb = v2rd.bias(gs, gate, dhat_dict)
        b_eff = b if (nb >= v2rd.MIN_HOURS and np.isfinite(b) and abs(b) <= v2rd.MAX_ABS_BIAS) else 0.0
        sh = core_b.shift(gs, shat_store, dts, 0.5, 10.0, 5, 15.0)
        # Also check how many residual days and what the most recent residual day was!
        dr = core_b.daily_residuals(gs, shat_store, dts)
        # Also compute am_mean (D-1 00-11 UTC mean spread)
        am = core_r.lag1_features(gs, pd.Series([dts]))["recent_y12"].iloc[0]
        day_meta.append({
            "day": day, "v2rd_bias": b, "v2rd_nb": nb, "v2rd_bias_eff": b_eff,
            "v2rb_shift": sh, "v2rb_n_res_days": len(dr),
            "v2rb_last_res_day": str(dr.index.max().date()) if len(dr) else None,
            "v2rb_ewma_raw": (sh / 0.5) if sh is not None else np.nan,
            "am_mean": am,
        })
    DM = pd.DataFrame(day_meta)
    H = H.merge(DM, on="day", how="left")

    section("2. CRITICAL CHECK: WHAT SHIFT DID v2rb ACTUALLY COMPUTE ON LIVE DAYS?")
    print("v2rb_shift & residual day coverage from 2025-02-10 onward:")
    dm_sub = DM[DM["day"] >= "2025-02-10"].merge(daily[["day", "strat_eff", "pnl_eur", "fill_rate"]], on="day")
    print(dm_sub[["day", "strat_eff", "pnl_eur", "v2rd_bias_eff", "v2rb_shift", "v2rb_n_res_days", "v2rb_last_res_day", "am_mean"]].round(2).to_string(index=False))

    # Invert s_hat_used from pnl.jsonl orders wherever d_hat_any is available!
    # Rule for n=1, beta=1:
    #   if strat_eff in ('v2rd', 'v2rb'): d_ref = d_hat + v2rd_bias_eff
    #   else (v2, v2r): d_ref = d_hat
    #   price = d_ref + sgn * (abs(s_used) - K_REAL * mw)  (unless clipped to floor/cap)
    #   if mw < 19.999: abs(s_used) = 2 * K_REAL * mw
    H["d_ref"] = np.where(H["strat_eff"].isin(["v2rd", "v2rb"]), H["d_hat_any"] + H["v2rd_bias_eff"], H["d_hat_any"])
    imp_s = H["sgn"] * ((H["price"] - H["d_ref"]) * H["sgn"] + K_REAL * H["mw"])
    H["s_used_imp"] = np.where(H["mw"] < 19.999, H["sgn"] * 2 * K_REAL * H["mw"], imp_s)
    # Remove v2rb_shift ONLY when strat_eff == 'v2rb'
    H["shift_applied"] = np.where(H["strat_eff"] == "v2rb", H["v2rb_shift"].fillna(0.0), 0.0)
    H["s_base_imp"] = H["s_used_imp"] - H["shift_applied"]

    # Validate inversion on days with s_hat_v2rb_log (2025-03-15..03-18)
    chk = H.dropna(subset=["s_hat_v2rb_log", "s_base_imp"])
    if len(chk):
        diff = chk["s_base_imp"] - chk["s_hat_v2rb_log"]
        print(f"\nInversion sanity check on {len(chk)} hours (days {chk['day'].min()}..{chk['day'].max()}):")
        print(f"  max |s_base_imp - s_hat_v2rb_log| = {diff.abs().max():.4f} EUR/MWh, median = {diff.abs().median():.4f}")

    # Monthly and per-block breakdown across ALL live data (Jan, Feb, Mar<=14, Mar 15-18, Mar all)
    section("3. MIDDAY (09-15 UTC) & NIGHT (19-04 UTC) & SHOULDER DECOMPOSITION")
    H["month"] = H["day"].str[:7]
    H["period"] = np.where(H["day"] < "2025-02-01", "2025-01",
                  np.where(H["day"] < "2025-03-01", "2025-02",
                  np.where(H["day"] <= "2025-03-14", "2025-03(01-14)", "2025-03(15-18)")))
    H["block"] = np.where(H["hour"].isin(range(9, 16)), "09-15_solar",
                 np.where(H["hour"].isin([19, 20, 21, 22, 23, 0, 1, 2, 3, 4]), "19-04_night",
                 np.where(H["hour"].isin([5, 6, 7, 8]), "05-08_morn", "16-18_eve")))
    H["wrong_fill"] = np.where((H["filled"] > 0) & (H["sgn"] * H["spread"] < 0), H["filled"], 0.0)
    H["right_side"] = (H["sgn"] * H["spread"] > 0).astype(float)

    def summarize_block(df: pd.DataFrame) -> pd.DataFrame:
        g = df.groupby(["period", "block"])
        return pd.DataFrame({
            "n_h": g.size(),
            "pnl": g["pnl"].sum(),
            "fill_mwh": g["filled"].sum(),
            "fill_rate": g["filled"].sum() / g["mw"].sum(),
            "wrong_mw%": g["wrong_fill"].sum() / g["filled"].sum().clip(lower=1e-9) * 100,
            "buy%": (df["side"] == "buy").groupby([df["period"], df["block"]]).mean() * 100,
            "spread_mean": g["spread"].mean(),
            "spread_sd": g["spread"].std(),
            "s_used_mean": g["s_used_imp"].mean(),
            "s_base_mean": g["s_base_imp"].mean(),
            "shift_mean": g["shift_applied"].mean(),
            "err_used": (df["spread"] - df["s_used_imp"]).groupby([df["period"], df["block"]]).mean(),
            "err_base": (df["spread"] - df["s_base_imp"]).groupby([df["period"], df["block"]]).mean(),
            "rmse_used": ((df["spread"] - df["s_used_imp"]) ** 2).groupby([df["period"], df["block"]]).mean().apply(np.sqrt),
        })

    # Exclude v0 days (2025-01-01..01-04 only traded 2h) or show all
    print("All settled live hours (incl. v0 Jan 1-4):")
    print(summarize_block(H).round(2).to_string())

    # Detailed hour-by-hour for Night (19-04) and Midday (09-15) across Jan, Feb, Mar(01-14), Mar(all)
    section("4. NIGHT BLOCK (19-04 UTC) & EVENING RAMP (16-20 UTC) HOUR-BY-HOUR")
    for p_lab, sub in [("Jan (v2+)", H[(H["month"] == "2025-01") & (H["strat_eff"] != "v0")]),
                       ("Feb", H[H["month"] == "2025-02"]),
                       ("Mar 01-14", H[(H["day"] >= "2025-03-01") & (H["day"] <= "2025-03-14")]),
                       ("Mar all (01-18)", H[H["month"] == "2025-03"])]:
        g = sub.groupby("hour")
        t = pd.DataFrame({
            "n": g.size(),
            "pnl": g["pnl"].sum(),
            "fill%": g["filled"].sum() / g["mw"].sum() * 100,
            "wrong%": g["wrong_fill"].sum() / g["filled"].sum().clip(lower=1e-9) * 100,
            "buy%": (sub["side"] == "buy").groupby(sub["hour"]).mean() * 100,
            "sp_mean": g["spread"].mean(),
            "sp_sd": g["spread"].std(),
            "s_used": g["s_used_imp"].mean(),
            "s_base": g["s_base_imp"].mean(),
            "shift": g["shift_applied"].mean(),
            "err_used": (sub["spread"] - sub["s_used_imp"]).groupby(sub["hour"]).mean(),
        })
        print(f"\n--- {p_lab} (days={sub['day'].nunique()}) ---")
        print(t.round(1).to_string())

    # Midday 09-15 UTC weekly progression + v2rb shift impact!
    section("5. MIDDAY (09-15 UTC) & NIGHT (19-04 UTC) COUNTERFACTUAL: DOES v2rb SHIFT HELP OR HURT?")
    # Part A: On actual live v2rb days (where s_base_imp and shift_applied are known!)
    v2rb_live = H[(H["strat_eff"] == "v2rb") & H["s_base_imp"].notna()].copy()
    print(f"Actual live v2rb hours with inverted s_base: {len(v2rb_live)} ({v2rb_live['day'].min()}..{v2rb_live['day'].max()})")
    if len(v2rb_live):
        v2rb_live["real0"] = v2rb_live["realised"] + K_REAL * v2rb_live["sgn"] * v2rb_live["filled"]
        # Compare actual (with shift) vs no-shift (v2rd: s_hat = s_base_imp, d_ref = d_hat + bias)
        for label, s_col in [("v2rb (actual +shift)", "s_used_imp"), ("v2rd (no shift)", "s_base_imp")]:
            nets, pnls, fills, wrongs = [], [], [], []
            for row in v2rb_live.itertuples():
                lad = sv2.ladder(getattr(row, s_col), row.d_ref, 20.0, 1, -500.0, 4000.0)
                net = 0.0
                for sd, lim, vol in lad:
                    f = (lim >= row.da) if sd == "buy" else (lim <= row.da)
                    if f:
                        net += vol if sd == "buy" else -vol
                pnl = net * (row.real0 - K_REAL * net - row.da)
                nets.append(net)
                pnls.append(pnl)
                fills.append(abs(net))
                wrongs.append(abs(net) if net * row.spread < 0 else 0.0)
            v2rb_live[f"net_{label}"] = nets
            v2rb_live[f"pnl_{label}"] = pnls
            v2rb_live[f"fill_{label}"] = fills
            v2rb_live[f"wrong_{label}"] = wrongs
            v2rb_live[f"buy_{label}"] = (v2rb_live[s_col] > 0).astype(float)

        for blk in ["ALL", "09-15_solar", "19-04_night", "05-08_morn", "16-18_eve"]:
            sub = v2rb_live if blk == "ALL" else v2rb_live[v2rb_live["block"] == blk]
            p_rb = sub["pnl_v2rb (actual +shift)"].sum()
            p_rd = sub["pnl_v2rd (no shift)"].sum()
            w_rb = sub["wrong_v2rb (actual +shift)"].sum() / max(1e-9, sub["fill_v2rb (actual +shift)"].sum()) * 100
            w_rd = sub["wrong_v2rd (no shift)"].sum() / max(1e-9, sub["fill_v2rd (no shift)"].sum()) * 100
            b_rb = sub["buy_v2rb (actual +shift)"].mean() * 100
            b_rd = sub["buy_v2rd (no shift)"].mean() * 100
            flips = ((sub["s_used_imp"] * sub["s_base_imp"]) < 0).sum()
            rmse_rb = np.sqrt(((sub["spread"] - sub["s_used_imp"]) ** 2).mean())
            rmse_rd = np.sqrt(((sub["spread"] - sub["s_base_imp"]) ** 2).mean())
            bias_rb = (sub["spread"] - sub["s_used_imp"]).mean()
            bias_rd = (sub["spread"] - sub["s_base_imp"]).mean()
            print(f"  {blk:12s} (n={len(sub):3d}): v2rb={p_rb:+8.0f} (wrong {w_rb:4.1f}%, buy {b_rb:4.1f}%, err {bias_rb:+5.1f}, rmse {rmse_rb:4.1f}) "
                  f"| v2rd={p_rd:+8.0f} (wrong {w_rd:4.1f}%, buy {b_rd:4.1f}%, err {bias_rd:+5.1f}, rmse {rmse_rd:4.1f}) "
                  f"| diff={p_rb - p_rd:+7.0f}, sign_flips={flips}")

    # Part B: Also check the earlier live replay (research/drift_fix/live_replay.parquet, 2025-01-05..02-12) by block!
    lr_path = ROOT / "research/drift_fix/live_replay.parquet"
    if lr_path.exists():
        LR = pd.read_parquet(lr_path)
        LR = LR[(LR["mw"] == 20.0) & (LR["variant"].isin(["v2rd", "v2rb"]))].copy()
        LR["block"] = np.where(LR["hour"].isin(range(9, 16)), "09-15_solar",
                      np.where(LR["hour"].isin([19, 20, 21, 22, 23, 0, 1, 2, 3, 4]), "19-04_night",
                      np.where(LR["hour"].isin([5, 6, 7, 8]), "05-08_morn", "16-18_eve")))
        print(f"\nLive replay (2025-01-05..02-12, {LR['day'].nunique()} days) v2rb vs v2rd by block @20MW:")
        for blk in ["ALL", "09-15_solar", "19-04_night", "05-08_morn", "16-18_eve"]:
            sub = LR if blk == "ALL" else LR[LR["block"] == blk]
            p_rb = sub[sub["variant"] == "v2rb"]
            p_rd = sub[sub["variant"] == "v2rd"]
            print(f"  {blk:12s}: v2rb={p_rb['pnl'].sum():+8.0f} (buy {(p_rb['s_hat']>0).mean()*100:4.1f}%, err {(p_rb['spread']-p_rb['s_hat']).mean():+5.1f}) "
                  f"| v2rd={p_rd['pnl'].sum():+8.0f} (buy {(p_rd['s_hat']>0).mean()*100:4.1f}%, err {(p_rd['spread']-p_rd['s_hat']).mean():+5.1f}) "
                  f"| diff={p_rb['pnl'].sum() - p_rd['pnl'].sum():+7.0f}")

    # Part C: Midday drift round-over-round (using live fundamentals Jan 1 - Feb 12 + live PnL Jan 5 - Mar 18)
    section("6. ROUND-BY-ROUND MIDDAY (09-15) & NIGHT (19-04) DRIFT (WEEKLY BUCKETS)")
    H_v2 = H[H["strat_eff"] != "v0"].copy()
    H_v2["week"] = pd.to_datetime(H_v2["day"]).dt.to_period("W").astype(str)
    for blk in ("09-15_solar", "19-04_night"):
        sub = H_v2[H_v2["block"] == blk]
        g = sub.groupby("week")
        t = pd.DataFrame({
            "days": g["day"].nunique(),
            "pnl": g["pnl"].sum(),
            "pnl/d": g["pnl"].sum() / g["day"].nunique(),
            "fill%": g["filled"].sum() / g["mw"].sum() * 100,
            "wrong%": g["wrong_fill"].sum() / g["filled"].sum().clip(lower=1e-9) * 100,
            "buy%": (sub["side"] == "buy").groupby(sub["week"]).mean() * 100,
            "sp_mean": g["spread"].mean(),
            "s_used": g["s_used_imp"].mean(),
            "s_base": g["s_base_imp"].mean(),
            "shift": g["shift_applied"].mean(),
            "err_used": (sub["spread"] - sub["s_used_imp"]).groupby(sub["week"]).mean(),
        })
        print(f"\nWeekly {blk}:")
        print(t.round(1).to_string())

    # Part D: Midday fundamentals decomposition on cached days (2025-01-01..02-12)
    fund_path = ROOT / "research/why_live/fund_hourly_all.csv"
    if fund_path.exists():
        F = pd.read_csv(fund_path)
        F["delivery_utc"] = pd.to_datetime(F["delivery_utc"], utc=True)
        F["hour"] = F["delivery_utc"].dt.hour
        F["day"] = F["delivery_utc"].dt.strftime("%Y-%m-%d")
        F["week"] = pd.to_datetime(F["day"]).dt.to_period("W").astype(str)
        FM = F.merge(H[["delivery_utc", "s_used_imp", "s_base_imp", "s_hat_seed", "pnl", "side", "filled"]], on="delivery_utc", how="left")
        print("\nMidday (09-15 UTC) fundamentals vs model (cached days 2025-01-01..02-12) by week:")
        fm_sol = FM[FM["hour"].isin(range(9, 16))]
        print(fm_sol.groupby("week")[["spread_eur_mwh", "s_hat_seed", "c_solar", "c_wind", "c_load", "c_thermal", "resid", "d_solar", "solar_mw"]].mean().round(1).to_string())
        print("\nNight (19-04 UTC) fundamentals vs model (cached days 2025-01-01..02-12) by week:")
        fm_ngt = FM[FM["hour"].isin([19, 20, 21, 22, 23, 0, 1, 2, 3, 4])]
        print(fm_ngt.groupby("week")[["spread_eur_mwh", "s_hat_seed", "c_solar", "c_wind", "c_load", "c_thermal", "resid", "d_wind", "d_load"]].mean().round(1).to_string())

    # 7. TAIL-DAY ATTRIBUTION
    section("7. TAIL-DAY ATTRIBUTION (TOP 8 WORST LIVE DAYS + FIVE NAMED DAYS)")
    print("Top 10 worst live days overall (through latest settled):")
    print(daily.sort_values("pnl_eur").head(10)[["day", "strat_eff", "pnl_eur", "traded_mwh", "hit_rate", "fill_rate", "feeds", "error"]].round(2).to_string(index=False))

    worst5 = ["2025-03-05", "2025-02-28", "2025-03-10", "2025-02-15", "2025-02-11"]
    # Add any newer worst day if worse than -8468
    extra_worst = [d for d in daily.sort_values("pnl_eur").head(7)["day"].tolist() if d not in worst5]
    for d in worst5 + extra_worst:
        sub = H[H["day"] == d].sort_values("hour")
        drow = daily[daily["day"] == d].iloc[0]
        dm = DM[DM["day"] == d].iloc[0]
        print(f"\n--- TAIL DAY {d} | strat={drow['strat_eff']} | PnL={drow['pnl_eur']:+,.0f} EUR | fill={drow['fill_rate']:.2f} | feeds={drow['feeds']} | err='{drow['error']}' ---")
        print(f"    v2rd_bias={dm['v2rd_bias_eff']:+.1f} | v2rb_shift={dm['v2rb_shift']} | D-1 AM spread={dm['am_mean']:+.1f} | buys={(sub['side']=='buy').sum()}/24 | mean_spread={sub['spread'].mean():+.1f}")
        # Block summary for this day
        bsum = sub.groupby("block").agg(
            n=("hour", "size"), pnl=("pnl", "sum"), buys=("side", lambda s: (s == "buy").sum()),
            filled_mwh=("filled", "sum"), sp_mean=("spread", "mean"), sp_min=("spread", "min"), sp_max=("spread", "max"),
            da_mean=("da", "mean"), s_used=("s_used_imp", "mean"), s_base=("s_base_imp", "mean"),
        )
        print(bsum.round(1).to_string())
        # Check if cached fundamentals exist for this day!
        if fund_path.exists():
            fsub = F[F["day"] == d].sort_values("hour")
            if len(fsub):
                print("    REALIZED FUNDAMENTALS AVAILABLE (from cache):")
                print(fsub[["hour", "spread_eur_mwh", "d_solar", "d_wind", "d_load", "d_thermal", "c_solar", "c_wind", "c_load", "c_thermal", "resid"]].round(1).to_string(index=False))
                print("    Day-mean contributions (EUR/MWh):", fsub[["c_solar", "c_wind", "c_load", "c_thermal", "resid", "spread_eur_mwh"]].mean().round(2).to_dict())
                # Also check model's structural predictions from days_hourly.csv!
                dh_path = ROOT / "research/why_live/days_hourly.csv"
                if dh_path.exists():
                    dh_all = pd.read_csv(dh_path)
                    dh_d = dh_all[dh_all["day"] == d]
                    if len(dh_d):
                        scols = [c for c in dh_d.columns if c.startswith("sstr_") or c in ("s_noext", "s_implied", "d_hat")]
                        print("    Model structural parts (day mean):", dh_d[scols].mean().round(2).to_dict())
            else:
                print("    FUNDAMENTALS: NOT CACHED ON DISK (cache ends 2025-02-12); showing hourly spread/side/DA profile:")
                print(sub[["hour", "side", "price", "mw", "filled", "da", "realised", "spread", "pnl", "d_hat_any", "s_used_imp", "s_base_imp"]].round(1).to_string(index=False))

    # 8. SCALING RISK ARITHMETIC (20 MW -> 60 MW -> 180 MW)
    section("8. SCALING RISK: 20 MW -> 60 MW -> 180 MW")
    # Remove our own 20 MW impact to get counterfactual zero-position realised0 = realised + K_REAL * sgn * filled
    H_v2["real0"] = H_v2["realised"] + K_REAL * H_v2["sgn"] * H_v2["filled"]
    # Method A: Pure fill-preserved scaling (same fill fraction per hour, scaled to L MW, with self-impact -K*q^2)
    # Method B: Exact v2.ladder(s_used_imp, d_ref, L, n=10 for 60/180 and n=1 for 20) where d_hat is available
    print("\n--- Method A: Same-fill-fraction scaling of ALL live v2+ rounds (with & without self-impact K=0.0195) ---")
    for win_name, sub in [("All v2+ (01-05..03-18)", H_v2),
                          ("Since 02-10 (02-10..03-18)", H_v2[H_v2["day"] >= "2025-02-10"]),
                          ("March 01-14", H_v2[(H_v2["day"] >= "2025-03-01") & (H_v2["day"] <= "2025-03-14")]),
                          ("March all (01-18)", H_v2[H_v2["day"] >= "2025-03-01"])]:
        nd = sub["day"].nunique()
        print(f"\nWindow: {win_name} ({nd} days)")
        for L in (20.0, 60.0, 180.0):
            scale = L / 20.0
            net = sub["sgn"] * sub["filled"] * scale
            # No-impact linear scaling of actual PnL
            pnl_lin = sub["pnl"] * scale
            # With quadratic self-impact on real0: net * (real0 - K*net - da)
            pnl_imp = net * (sub["real0"] - K_REAL * net - sub["da"])
            d_lin = pnl_lin.groupby(sub["day"]).sum()
            d_imp = pnl_imp.groupby(sub["day"]).sum()
            # Rolling 20-day sum min (vs rollback thresholds)
            r20_imp = d_imp.rolling(20).sum().min() if len(d_imp) >= 20 else np.nan
            # Max drawdown
            cum = d_imp.cumsum()
            mdd = (cum - cum.cummax()).min()
            # Night & solar block totals with impact
            p_sol = pnl_imp[sub["block"] == "09-15_solar"].sum()
            p_ngt = pnl_imp[sub["block"] == "19-04_night"].sum()
            # Self-impact cost alone: K * net^2
            imp_cost = (K_REAL * (net ** 2)).sum()
            print(f"  {L:3.0f} MW: total={d_imp.sum():+10,.0f} (lin {d_lin.sum():+10,.0f}, self-imp -{imp_cost:,.0f} = -{imp_cost/nd:,.0f}/d) | "
                  f"mean/d={d_imp.mean():+8,.0f} sd={d_imp.std():8,.0f} | worst={d_imp.min():+10,.0f} p05={d_imp.quantile(0.05):+9,.0f} "
                  f"maxDD={mdd:+10,.0f} min20d={r20_imp if np.isfinite(r20_imp) else 0:+10,.0f} | sol={p_sol:+9,.0f} ngt={p_ngt:+9,.0f}")

    print("\n--- Five worst live days scaled to 60 MW and 180 MW (same fill, with self-impact K=0.0195) ---")
    rows_w = []
    for d in worst5:
        sub = H_v2[H_v2["day"] == d]
        row = {"day": d, "actual_20": sub["pnl"].sum(), "fill_mwh_20": sub["filled"].sum()}
        for L in (60.0, 180.0):
            net = sub["sgn"] * sub["filled"] * (L / 20.0)
            row[f"lin_{int(L)}"] = sub["pnl"].sum() * (L / 20.0)
            row[f"imp_{int(L)}"] = (net * (sub["real0"] - K_REAL * net - sub["da"])).sum()
            row[f"self_imp_{int(L)}"] = -(K_REAL * (net ** 2)).sum()
        rows_w.append(row)
    print(pd.DataFrame(rows_w).round(0).to_string(index=False))

    # Method B: Exact ladder replay (n=10 at 60/180 MW) on live hours with s_used_imp & d_ref!
    print("\n--- Method B: Exact v2.ladder replay (n=1@20, n=10@60/180) on hours with d_hat ---")
    sub_l = H_v2.dropna(subset=["s_used_imp", "d_ref"]).copy()
    print(f"Hours with d_hat & s_used_imp: {len(sub_l)} across {sub_l['day'].nunique()} days ({sub_l['day'].min()}..{sub_l['day'].max()})")
    for w_lab, df_w in [("All with d_hat", sub_l), ("Feb 10+ with d_hat", sub_l[sub_l["day"] >= "2025-02-10"]),
                        ("March with d_hat", sub_l[sub_l["day"] >= "2025-03-01"])]:
        if len(df_w) == 0:
            continue
        nd = df_w["day"].nunique()
        print(f"  {w_lab} ({nd} days):")
        for L, n_ord in [(20.0, 1), (60.0, 10), (180.0, 10)]:
            pnls, fills = [], []
            for r in df_w.itertuples():
                lad = sv2.ladder(r.s_used_imp, r.d_ref, L, n_ord, -500.0, 4000.0)
                net = 0.0
                for sd, lim, vol in lad:
                    if (lim >= r.da) if sd == "buy" else (lim <= r.da):
                        net += vol if sd == "buy" else -vol
                pnls.append(net * (r.real0 - K_REAL * net - r.da))
                fills.append(abs(net))
            s_pnl = pd.Series(pnls, index=df_w.index).groupby(df_w["day"]).sum()
            mean_mw = np.mean(fills)
            print(f"    {L:3.0f} MW (n={n_ord:2d}): total={s_pnl.sum():+10,.0f} mean/d={s_pnl.mean():+8,.0f} worst={s_pnl.min():+10,.0f} avg_fill_mw/h={mean_mw:.1f}")


if __name__ == "__main__":
    main()
