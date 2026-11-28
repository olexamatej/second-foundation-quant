"""Independent evaluation parts comparing a strategy against the Oracle Bot.

Each part takes a shared evaluation context (`PartContext`) and returns a structured
`PartResult(name, title, summary, tables, findings)` so parts can be run individually,
combined in any subset (`--parts waterfall,fundamentals,volatility,...`), or compared
side-by-side across candidate strategies (e.g. `v2` vs `v2r` vs `v3` vs `v4`).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from bot import oracle as orc
from bot.impact import REALISED_K_IMBALANCE
from sf_harness.oracle_core import COMPONENTS

ALL_PARTS = (
    "waterfall",
    "fundamentals",
    "volatility",
    "time_calendar",
    "execution_mm",
    "crowd",
)


@dataclass
class PartContext:
    """Shared precomputed runs for one strategy evaluated against the historical oracle."""

    strategy_spec: str
    strategy_mod: Any
    market: orc.HistoricalMarket
    days: list[tuple[str, pd.DataFrame]]
    limit_mw: float
    max_orders: int
    start: str
    end: str
    k_real: float
    crowd_flow: dict[pd.Timestamp, float]
    bot: orc.EvalResult
    oracle_full: orc.EvalResult
    oracle_sign: orc.EvalResult
    oracle_mm: orc.EvalResult
    preds: pd.DataFrame | None
    ablations: dict[str, orc.EvalResult] = field(default_factory=dict)


@dataclass
class PartResult:
    """Structured output for a single diagnostic part."""

    name: str
    title: str
    summary: dict[str, Any]
    tables: dict[str, pd.DataFrame] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)


def build_context(
    strategy_spec: str,
    market: orc.HistoricalMarket,
    *,
    start: str = "2023-07-01",
    end: str | None = None,
    limit_mw: float = 180.0,
    max_orders: int = 10,
    crowd_std_mw: float = 0.0,
    crowd_herd_beta: float = 0.0,
    k_real: float = REALISED_K_IMBALANCE,
    need_ablations: bool = True,
    shared_oracles: dict[str, orc.EvalResult] | None = None,
) -> PartContext:
    """Run the core strategy + oracle evaluations once and cache for all parts.

    Passing `shared_oracles` lets multi-strategy comparisons reuse the exact same oracle
    runs without recomputing them.
    """
    days = market.slice_days(start, end)
    all_hours = pd.DatetimeIndex(pd.concat([d["delivery_utc"] for _, d in days]))
    crowd_flow = orc.make_crowd_flow(
        all_hours,
        crowd_std_mw=crowd_std_mw,
        crowd_herd_beta=crowd_herd_beta,
        spreads_by_t=market.truth_by_t,
    )
    mod, decide_fn = orc._load_module_and_fn(strategy_spec)
    kw = dict(
        start=start,
        end=end,
        limit_mw=limit_mw,
        max_orders=max_orders,
        crowd_flow=crowd_flow,
        k_real=k_real,
    )

    preds = orc._extract_predictions(mod, market, days, limit_mw, max_orders) if need_ablations else None
    has_std_ladder = (
        preds is not None
        and strategy_spec.endswith(":decide")
        and (getattr(mod, "ladder", None) is not None or getattr(mod, "v2", None) is not None)
    )
    if has_std_ladder:
        bot_res = orc.evaluate_bot(
            strategy_spec,
            orc.make_ablation_decide(mod, preds, market, kind="baseline_pred", crowd_flow=crowd_flow, k_real=k_real),
            market,
            **kw,
        )
    else:
        bot_res = orc.evaluate_bot(strategy_spec, decide_fn, market, **kw)

    if shared_oracles is not None and "oracle_full" in shared_oracles:
        oracle_full = shared_oracles["oracle_full"]
        oracle_sign = shared_oracles["oracle_sign"]
        oracle_mm = shared_oracles["oracle_mm"]
    else:
        oracle_full = orc.evaluate_bot(
            "oracle:full (L2)",
            orc.make_oracle_decide(market, mode="full", crowd_flow=crowd_flow, k_real=k_real),
            market,
            **kw,
        )
        oracle_sign = orc.evaluate_bot(
            "oracle:sign_cap",
            orc.make_oracle_decide(market, mode="sign_only", crowd_flow=crowd_flow, k_real=k_real),
            market,
            **kw,
        )
        oracle_mm = orc.evaluate_bot(
            "oracle:mm_2sided",
            orc.make_mm_oracle_decide(market, k_real=k_real, use_true_fair=True),
            market,
            **kw,
        )
        if shared_oracles is not None:
            shared_oracles["oracle_full"] = oracle_full
            shared_oracles["oracle_sign"] = oracle_sign
            shared_oracles["oracle_mm"] = oracle_mm

    ablations: dict[str, orc.EvalResult] = {}
    if need_ablations and preds is not None:
        ablation_specs = [
            ("L0_taker_same_size", "taker_same_size"),
            ("L0_2sided_MM_book", "oracle_mm_two_sided"),
            ("swap:oracle_DA_price", "oracle_da"),
            ("swap:oracle_vol_sizing", "oracle_vol_size"),
            ("swap:oracle_sign_only", "oracle_sign_strat_size"),
            ("L1:oracle_spread+strat_DA", "oracle_spread_L1"),
            ("L1+:oracle_spread+oracle_DA", "oracle_spread_and_da"),
        ]
        for label, kind in ablation_specs:
            ab_dec = orc.make_ablation_decide(mod, preds, market, kind=kind, crowd_flow=crowd_flow, k_real=k_real)
            ablations[label] = orc.evaluate_bot(label, ab_dec, market, **kw)

    return PartContext(
        strategy_spec=strategy_spec,
        strategy_mod=mod,
        market=market,
        days=days,
        limit_mw=limit_mw,
        max_orders=max_orders,
        start=str(start),
        end=str(end) if end else str(days[-1][0]),
        k_real=k_real,
        crowd_flow=crowd_flow,
        bot=bot_res,
        oracle_full=oracle_full,
        oracle_sign=oracle_sign,
        oracle_mm=oracle_mm,
        preds=preds,
        ablations=ablations,
    )


def _merge_bot_oracle(ctx: PartContext) -> pd.DataFrame:
    hb = ctx.bot.hourly.copy()
    ho = ctx.oracle_full.hourly[["delivery_utc", "pnl", "abs_fill_mw", "net_mw"]].rename(
        columns={"pnl": "oracle_pnl", "abs_fill_mw": "oracle_mw", "net_mw": "oracle_net_mw"}
    )
    m = hb.merge(ho, on="delivery_utc", how="inner")
    if ctx.preds is not None and "s_hat" in ctx.preds.columns:
        pr = ctx.preds.reindex(m["delivery_utc"])
        m["s_hat"] = pr["s_hat"].to_numpy(float)
        if "d_hat" in pr.columns:
            m["d_hat"] = pr["d_hat"].to_numpy(float)
    return m


def _bucket_table(m: pd.DataFrame, group_col: str, order: list[str] | None = None) -> pd.DataFrame:
    rows = []
    groups = order if order is not None else list(m[group_col].dropna().unique())
    for grp in groups:
        g = m[m[group_col] == grp]
        if g.empty:
            continue
        bot_pnl = float(g["pnl"].sum())
        orc_pnl = float(g["oracle_pnl"].sum())
        req = g["req_mw"] > 0
        filled = g["filled"]
        hit = float((g.loc[filled, "dir_hit"] == 1).mean()) if filled.any() else 0.0
        vol_mw = float(g["abs_fill_mw"].sum())
        rows.append({
            "bucket": str(grp),
            "hours": int(len(g)),
            "avg_|sp|": round(float(g["spread_mkt"].abs().mean()), 1),
            "bot_pnl": round(bot_pnl),
            "oracle_pnl": round(orc_pnl),
            "capture%": round(100.0 * bot_pnl / orc_pnl, 1) if orc_pnl > 0 else 0.0,
            "gap_eur": round(orc_pnl - bot_pnl),
            "fill%": round(100.0 * float(filled.sum() / req.sum()), 1) if req.sum() else 0.0,
            "avg_mw": round(float(g.loc[filled, "abs_fill_mw"].mean()), 1) if filled.any() else 0.0,
            "orc_mw": round(float(g["oracle_mw"].mean()), 1),
            "hit%": round(100.0 * hit, 1),
            "impact/MWh": round(float((g["da_slippage_eur"] + g["real_impact_eur"]).sum() / vol_mw), 2) if vol_mw > 0 else 0.0,
        })
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# PART 1: Waterfall (Signal vs DA-price vs Sizing/Execution)
# ---------------------------------------------------------------------------

def eval_waterfall_part(ctx: PartContext) -> PartResult:
    bot = ctx.bot
    orc_full = ctx.oracle_full
    ceiling = orc_full.mean_daily_pnl
    no_imp_daily = orc_full.hourly.assign(ni=ctx.limit_mw * orc_full.hourly["spread_mkt"].abs()).groupby("day")["ni"].sum()
    frictionless_d = float(no_imp_daily.mean())

    rows = []

    def _row(label: str, res: orc.EvalResult) -> None:
        dm, tv = orc.paired_t(res.daily["pnl"], bot.daily["pnl"])
        rows.append({
            "variant": label,
            "total_EUR": round(res.total_pnl),
            "EUR/day": round(res.mean_daily_pnl),
            "d_vs_L0/d": round(dm),
            "t_vs_L0": round(tv, 2),
            "sharpe": round(res.sharpe_annual, 2),
            "capture%": round(100.0 * res.mean_daily_pnl / ceiling, 1) if ceiling > 0 else 0.0,
            "fill%": round(100.0 * float(res.hourly["filled"].sum()) / max(1, int((res.hourly["req_mw"] > 0).sum())), 1),
        })

    _row("L0 current bot", bot)
    for k, v in ctx.ablations.items():
        _row(k, v)
    _row("L2 oracle:mm_2sided", ctx.oracle_mm)
    _row("L2 oracle:sign_cap", ctx.oracle_sign)
    _row("L2 oracle:full", orc_full)

    l0 = bot.mean_daily_pnl
    summary: dict[str, Any] = {
        "bot_daily_eur": round(l0, 2),
        "oracle_daily_eur": round(ceiling, 2),
        "frictionless_daily_eur": round(frictionless_d, 2),
        "capture_pct": round(100.0 * l0 / ceiling, 2) if ceiling > 0 else 0.0,
        "total_gap_daily_eur": round(ceiling - l0, 2),
        "impact_tax_pct": round(100.0 * (1.0 - ceiling / max(1e-9, frictionless_d)), 2),
        "sharpe": round(bot.sharpe_annual, 2),
    }

    if ctx.ablations:
        l1 = ctx.ablations["L1:oracle_spread+strat_DA"].mean_daily_pnl
        l1_da = ctx.ablations["L1+:oracle_spread+oracle_DA"].mean_daily_pnl
        summary.update({
            "signal_gap_daily_eur": round(l1 - l0, 2),
            "da_error_at_L0_daily_eur": round(ctx.ablations["swap:oracle_DA_price"].mean_daily_pnl - l0, 2),
            "da_error_at_L1_daily_eur": round(l1_da - l1, 2),
            "sizing_book_gap_daily_eur": round(ceiling - l1_da, 2),
            "limit_vs_taker_daily_eur": round(l0 - ctx.ablations["L0_taker_same_size"].mean_daily_pnl, 2),
            "two_sided_mm_vs_L0_daily_eur": round(ctx.ablations["L0_2sided_MM_book"].mean_daily_pnl - l0, 2),
            "direction_gap_daily_eur": round(ctx.ablations["swap:oracle_sign_only"].mean_daily_pnl - l0, 2),
            "vol_sizing_gap_daily_eur": round(ctx.ablations["swap:oracle_vol_sizing"].mean_daily_pnl - l0, 2),
        })

    return PartResult(
        name="waterfall",
        title="PART 1 · CEILING WATERFALL (Signal vs DA-Price vs Execution)",
        summary=summary,
        tables={"waterfall": pd.DataFrame(rows)},
    )


# ---------------------------------------------------------------------------
# PART 2: Fundamentals (Wind / Solar / Load / Thermal / Residual)
# ---------------------------------------------------------------------------

def eval_fundamentals_part(ctx: PartContext) -> PartResult:
    m = _merge_bot_oracle(ctx).set_index("delivery_utc")
    f = ctx.market.fund_spreads.reindex(m.index)
    sp = m["spread_mkt"].to_numpy(float)
    orc_net = m["oracle_net_mw"].to_numpy(float)
    orc_tot = float(m["oracle_pnl"].sum())
    has_shat = "s_hat" in m.columns and m["s_hat"].notna().any()
    shat = m["s_hat"].to_numpy(float) if has_shat else None
    bot_net = m["net_mw"].to_numpy(float)
    bot_pnl = m["pnl"].to_numpy(float)

    rows = []
    # Also compute per-dominant-driver bucket (hours where each fundamental is the largest |s_c|)
    comp_col_map = {
        "wind": "s_wind",
        "solar": "s_solar",
        "load": "s_load",
        "thermal": "s_thermal",
        "residual": "s_resid" if "s_resid" in f.columns else "s_residual",
    }
    comp_cols = [comp_col_map[c] for c in COMPONENTS]
    abs_mat = f[comp_cols].abs()
    col_to_name = {v: k for k, v in comp_col_map.items()}
    dom = abs_mat.idxmax(axis=1).map(col_to_name)

    for c in COMPONENTS:
        col = comp_col_map[c]
        s_c = f[col].to_numpy(float)
        valid = np.isfinite(s_c) & np.isfinite(sp)
        s_v = s_c[valid]
        sp_v = sp[valid]
        # Contribution to oracle ceiling = sum(oracle_net_mw * s_c)
        contrib = float(np.sum(orc_net[valid] * s_v))
        share = 100.0 * contrib / max(1e-9, float(np.sum(orc_net[valid] * sp_v)))
        # Standalone PnL if you only knew this fundamental perfectly
        q_c = np.clip(np.abs(s_v) / (2.0 * (0.0086 + ctx.k_real)), 0.0, ctx.limit_mw)
        signed_q = np.sign(s_v) * q_c
        standalone = float(np.sum(signed_q * (sp_v - (0.0086 + ctx.k_real) * signed_q)))
        # How well does our bot capture this fundamental?
        corr_sp = float(np.corrcoef(s_v, sp_v)[0, 1]) if np.std(s_v) > 0 else 0.0
        corr_net = float(np.corrcoef(s_v, bot_net[valid])[0, 1]) if np.std(s_v) > 0 and np.std(bot_net[valid]) > 0 else 0.0
        corr_shat = (
            float(np.corrcoef(s_v, shat[valid])[0, 1])
            if (shat is not None and np.std(s_v) > 0 and np.std(shat[valid]) > 0)
            else float("nan")
        )
        # Subset where this fundamental is the dominant driver of the hour's spread
        dom_mask = (dom == c).to_numpy()
        dom_orc = float(m.loc[dom_mask, "oracle_pnl"].sum())
        dom_bot = float(m.loc[dom_mask, "pnl"].sum())
        dom_filled = m.loc[dom_mask & m["filled"].to_numpy()]
        dom_hit = float((dom_filled["dir_hit"] == 1).mean()) if len(dom_filled) else 0.0
        rows.append({
            "component": c,
            "share%": round(share, 1),
            "contrib_EUR": round(contrib),
            "standalone_EUR": round(standalone),
            "std_EUR": round(float(np.std(s_v)), 2),
            "corr_spread": round(corr_sp, 3),
            "corr_s_hat": round(corr_shat, 3) if np.isfinite(corr_shat) else None,
            "corr_net_mw": round(corr_net, 3),
            "dom_hours": int(dom_mask.sum()),
            "dom_capture%": round(100.0 * dom_bot / dom_orc, 1) if dom_orc > 0 else 0.0,
            "dom_hit%": round(100.0 * dom_hit, 1),
            "dom_gap_EUR": round(dom_orc - dom_bot),
        })

    df = pd.DataFrame(rows)
    # Signal quality summary on total spread
    sig_metrics: dict[str, Any] = {"oracle_total_eur": round(orc_tot, 2)}
    if shat is not None:
        ok = np.isfinite(shat) & np.isfinite(sp)
        ss_res = float(np.sum((sp[ok] - shat[ok]) ** 2))
        ss_tot = float(np.sum((sp[ok] - np.mean(sp[ok])) ** 2))
        sig_metrics["s_hat_corr"] = round(float(np.corrcoef(shat[ok], sp[ok])[0, 1]), 4)
        sig_metrics["s_hat_r2"] = round(1.0 - ss_res / max(1e-9, ss_tot), 4)
        sig_metrics["s_hat_mae"] = round(float(np.mean(np.abs(sp[ok] - shat[ok]))), 2)
        sig_metrics["s_hat_bias"] = round(float(np.mean(shat[ok] - sp[ok])), 2)
        sig_metrics["s_hat_std_ratio"] = round(float(np.std(shat[ok]) / max(1e-9, np.std(sp[ok]))), 3)
    if "d_hat" in m.columns and m["d_hat"].notna().any():
        dhat = m["d_hat"].to_numpy(float)
        da = m["da_base"].to_numpy(float)
        ok = np.isfinite(dhat) & np.isfinite(da)
        sig_metrics["d_hat_mae"] = round(float(np.mean(np.abs(da[ok] - dhat[ok]))), 2)
        sig_metrics["d_hat_bias"] = round(float(np.mean(dhat[ok] - da[ok])), 2)
    sig_metrics["weakest_major_component"] = (
        df[df["share%"] >= 8.0].sort_values("dom_capture%").iloc[0]["component"]
        if len(df[df["share%"] >= 8.0])
        else None
    )

    return PartResult(
        name="fundamentals",
        title="PART 2 · FUNDAMENTAL SIGNALS (Wind / Solar / Load / Thermal / Residual)",
        summary=sig_metrics,
        tables={"fundamentals": df},
    )


# ---------------------------------------------------------------------------
# PART 3: Volatility, Tails & Asymmetry
# ---------------------------------------------------------------------------

def eval_volatility_part(ctx: PartContext) -> PartResult:
    m = _merge_bot_oracle(ctx)
    m["abs_spread_q"] = pd.qcut(m["spread_mkt"].abs(), q=4, labels=["Q1_calm", "Q2_low", "Q3_high", "Q4_extreme"]).astype(str)
    v15 = m["vol_15m"].fillna(m["vol_15m"].median())
    m["vol_15m_q"] = pd.qcut(v15.rank(method="first"), q=4, labels=["Q1_low15m", "Q2_med15m", "Q3_hi15m", "Q4_spike15m"]).astype(str)
    # Signed spread asymmetry (positive vs negative, moderate vs tail)
    bins = [-np.inf, -60.0, -20.0, 0.0, 20.0, 60.0, np.inf]
    labels = ["<-60_crash", "-60..-20_neg", "-20..0_mild_neg", "0..+20_mild_pos", "+20..+60_pos", ">+60_spike"]
    m["signed_tail"] = pd.cut(m["spread_mkt"], bins=bins, labels=labels).astype(str)

    t_abs = _bucket_table(m, "abs_spread_q", ["Q1_calm", "Q2_low", "Q3_high", "Q4_extreme"])
    t_15m = _bucket_table(m, "vol_15m_q", ["Q1_low15m", "Q2_med15m", "Q3_hi15m", "Q4_spike15m"])
    t_tail = _bucket_table(m, "signed_tail", labels)

    # Calibration check: predicted |s_hat| quartiles vs actual win rate & PnL
    tables: dict[str, pd.DataFrame] = {
        "abs_spread_quartiles": t_abs,
        "vol_15m_quartiles": t_15m,
        "signed_tails": t_tail,
    }
    if "s_hat" in m.columns and m["s_hat"].notna().any():
        m["pred_conf_q"] = pd.qcut(m["s_hat"].abs().rank(method="first"), q=4,
                                   labels=["P1_weak_sig", "P2_mod_sig", "P3_strong_sig", "P4_max_sig"]).astype(str)
        tables["confidence_calibration"] = _bucket_table(
            m, "pred_conf_q", ["P1_weak_sig", "P2_mod_sig", "P3_strong_sig", "P4_max_sig"]
        )

    q1_row = t_abs[t_abs["bucket"] == "Q1_calm"].iloc[0]
    q4_row = t_abs[t_abs["bucket"] == "Q4_extreme"].iloc[0]
    neg_pnl = float(m[m["spread_mkt"] < 0]["pnl"].sum())
    neg_orc = float(m[m["spread_mkt"] < 0]["oracle_pnl"].sum())
    pos_pnl = float(m[m["spread_mkt"] > 0]["pnl"].sum())
    pos_orc = float(m[m["spread_mkt"] > 0]["oracle_pnl"].sum())

    summary = {
        "q1_calm_bot_pnl": float(q1_row["bot_pnl"]),
        "q1_calm_capture_pct": float(q1_row["capture%"]),
        "q4_extreme_capture_pct": float(q4_row["capture%"]),
        "q4_extreme_gap_eur": float(q4_row["gap_eur"]),
        "pos_spread_capture_pct": round(100.0 * pos_pnl / max(1e-9, pos_orc), 1),
        "neg_spread_capture_pct": round(100.0 * neg_pnl / max(1e-9, neg_orc), 1),
        "pos_neg_asymmetry_pp": round(100.0 * pos_pnl / max(1e-9, pos_orc) - 100.0 * neg_pnl / max(1e-9, neg_orc), 1),
    }

    return PartResult(
        name="volatility",
        title="PART 3 · VOLATILITY, TAILS & CONFIDENCE CALIBRATION",
        summary=summary,
        tables=tables,
    )


# ---------------------------------------------------------------------------
# PART 4: Time & Calendar (UTC Hour Blocks, Weekday/Weekend, Monthly Drift)
# ---------------------------------------------------------------------------

def eval_time_calendar_part(ctx: PartContext) -> PartResult:
    m = _merge_bot_oracle(ctx)
    m["hour_block"] = pd.cut(
        m["hour"],
        bins=[-1, 5, 11, 17, 23],
        labels=["00-05_night", "06-11_morn", "12-17_solar", "18-23_eve"],
    ).astype(str)
    dt = pd.to_datetime(m["delivery_utc"], utc=True)
    m["day_type"] = np.where(dt.dt.dayofweek >= 5, "weekend", "weekday")
    m["month"] = dt.dt.strftime("%Y-%m")

    t_hr = _bucket_table(m, "hour_block", ["00-05_night", "06-11_morn", "12-17_solar", "18-23_eve"])
    t_day = _bucket_table(m, "day_type", ["weekday", "weekend"])
    t_mon = _bucket_table(m, "month", sorted(m["month"].unique()))

    worst_hr = t_hr.sort_values("capture%").iloc[0]
    best_hr = t_hr.sort_values("capture%").iloc[-1]
    wkd = t_day[t_day["bucket"] == "weekday"].iloc[0]
    wke = t_day[t_day["bucket"] == "weekend"].iloc[0]

    summary = {
        "worst_hour_block": str(worst_hr["bucket"]),
        "worst_hour_capture_pct": float(worst_hr["capture%"]),
        "best_hour_block": str(best_hr["bucket"]),
        "best_hour_capture_pct": float(best_hr["capture%"]),
        "hour_block_spread_pp": round(float(best_hr["capture%"] - worst_hr["capture%"]), 1),
        "weekday_capture_pct": float(wkd["capture%"]),
        "weekend_capture_pct": float(wke["capture%"]),
        "weekend_gap_pp": round(float(wkd["capture%"] - wke["capture%"]), 1),
        "worst_month": str(t_mon.sort_values("capture%").iloc[0]["bucket"]) if len(t_mon) else None,
        "worst_month_capture_pct": float(t_mon.sort_values("capture%").iloc[0]["capture%"]) if len(t_mon) else None,
    }

    return PartResult(
        name="time_calendar",
        title="PART 4 · TIME-OF-DAY, CALENDAR & MONTHLY STABILITY",
        summary=summary,
        tables={
            "hour_blocks": t_hr,
            "weekday_vs_weekend": t_day,
            "monthly": t_mon,
        },
    )


# ---------------------------------------------------------------------------
# PART 5: Market Making & Execution (Fills, Adverse Selection, DA Steepness)
# ---------------------------------------------------------------------------

def eval_execution_mm_part(ctx: PartContext) -> PartResult:
    m = _merge_bot_oracle(ctx)
    mm_bot = orc.market_making_diagnostics(ctx.bot, ctx.oracle_full, ctx.limit_mw)
    mm_orc = orc.market_making_diagnostics(ctx.oracle_full, ctx.oracle_full, ctx.limit_mw)
    mm_2s = orc.market_making_diagnostics(ctx.oracle_mm, ctx.oracle_full, ctx.limit_mw)

    # Adverse selection diagnostic: compare filled vs unfilled hours on bot's own requested direction
    # (when `s_hat` is available, check whether unfilled hours would have been MORE profitable -> adverse selection!)
    adv_rows = []
    if "s_hat" in m.columns and m["s_hat"].notna().any():
        req = m[m["req_mw"] > 0].copy()
        req["pred_sign"] = np.sign(req["s_hat"])
        req["hyp_edge_per_mwh"] = req["pred_sign"] * req["spread_mkt"]
        for lbl, mask in [("filled_hours", req["filled"]), ("unfilled_hours", ~req["filled"])]:
            sub = req[mask]
            if len(sub):
                adv_rows.append({
                    "subset": lbl,
                    "hours": int(len(sub)),
                    "avg_|s_hat|": round(float(sub["s_hat"].abs().mean()), 2),
                    "avg_|spread|": round(float(sub["spread_mkt"].abs().mean()), 2),
                    "sign_hit%": round(100.0 * float((sub["hyp_edge_per_mwh"] > 0).mean()), 1),
                    "avg_edge/MWh": round(float(sub["hyp_edge_per_mwh"].mean()), 2),
                    "da_err_signed": round(float((sub["da_base"] - sub["d_hat"]).mean()), 2) if "d_hat" in sub.columns else None,
                })

    # DA curve steepness quartiles (liquidity regimes)
    m["k_da_q"] = pd.qcut(m["k_da_180"].rank(method="first"), q=4,
                          labels=["Q1_liquid", "Q2_norm", "Q3_thin", "Q4_steep"]).astype(str)
    t_kda = _bucket_table(m, "k_da_q", ["Q1_liquid", "Q2_norm", "Q3_thin", "Q4_steep"])

    mm_comp = pd.DataFrame([
        {
            "bot": lbl,
            "EUR/d": round(d["daily_pnl"]),
            "capture%": round(d["oracle_capture_pct"], 1),
            "fillH%": round(d["fill_rate_hrs_pct"], 1),
            "fillMW%": round(d["fill_rate_mw_pct"], 1),
            "avgMW": round(d["mean_fill_mw"], 1),
            "hit%": round(d["hit_rate_pct"], 1),
            "gross/MWh": round(d["gross_eur_mwh"], 2),
            "DA_slp": round(d["da_slip_eur_mwh"], 2),
            "real_imp": round(d["real_imp_eur_mwh"], 2),
            "net/MWh": round(d["net_eur_mwh"], 2),
        }
        for lbl, d in [("current bot", mm_bot), ("oracle:mm_2sided", mm_2s), ("oracle:full", mm_orc)]
    ])

    adverse_selection_gap = None
    if len(adv_rows) == 2:
        # Positive means unfilled hours had HIGHER directional edge than filled hours (adverse selection!)
        adverse_selection_gap = round(adv_rows[1]["avg_edge/MWh"] - adv_rows[0]["avg_edge/MWh"], 2)

    summary = {
        "fill_rate_hrs_pct": round(mm_bot["fill_rate_hrs_pct"], 1),
        "fill_rate_mw_pct": round(mm_bot["fill_rate_mw_pct"], 1),
        "hit_rate_pct": round(mm_bot["hit_rate_pct"], 1),
        "da_slip_eur_mwh": round(mm_bot["da_slip_eur_mwh"], 2),
        "real_imp_eur_mwh": round(mm_bot["real_imp_eur_mwh"], 2),
        "net_eur_mwh": round(mm_bot["net_eur_mwh"], 2),
        "adverse_selection_edge_gap_eur_mwh": adverse_selection_gap,
        "limit_vs_taker_daily_eur": (
            round(ctx.bot.mean_daily_pnl - ctx.ablations["L0_taker_same_size"].mean_daily_pnl, 1)
            if "L0_taker_same_size" in ctx.ablations else None
        ),
    }

    tables: dict[str, pd.DataFrame] = {"execution_summary": mm_comp, "da_steepness": t_kda}
    if adv_rows:
        tables["adverse_selection"] = pd.DataFrame(adv_rows)

    return PartResult(
        name="execution_mm",
        title="PART 5 · MARKET MAKING & EXECUTION (Fills, Adverse Selection, Curve Impact)",
        summary=summary,
        tables=tables,
    )


# ---------------------------------------------------------------------------
# PART 6: Multi-Player Crowd Stress Test (MM vs Taker under Crowd Flow)
# ---------------------------------------------------------------------------

def eval_crowd_part(
    ctx: PartContext,
    *,
    scenarios: tuple[tuple[str, float, float], ...] = (
        ("zero_crowd", 0.0, 0.0),
        ("noise_400MW", 400.0, 0.0),
        ("herd_500MW", 250.0, 500.0),
        ("heavy_herd_1000MW", 400.0, 1000.0),
    ),
) -> PartResult:
    """Stress-test the strategy vs Taker, 2-sided MM, and Oracle under synthetic crowd flows."""
    all_hours = pd.DatetimeIndex(pd.concat([d["delivery_utc"] for _, d in ctx.days]))
    rows = []
    for name, c_std, c_herd in scenarios:
        cf = orc.make_crowd_flow(
            all_hours,
            crowd_std_mw=c_std,
            crowd_herd_beta=c_herd,
            spreads_by_t=ctx.market.truth_by_t,
            seed=42,
        )
        kw = dict(
            start=ctx.start,
            end=None if ctx.end == str(ctx.days[-1][0]) else ctx.end,
            limit_mw=ctx.limit_mw,
            max_orders=ctx.max_orders,
            crowd_flow=cf,
            k_real=ctx.k_real,
        )
        if c_std == 0.0 and c_herd == 0.0 and not ctx.crowd_flow:
            r_bot = ctx.bot
            r_orc = ctx.oracle_full
            r_taker = ctx.ablations.get("L0_taker_same_size")
            r_mm2 = ctx.ablations.get("L0_2sided_MM_book")
        else:
            if ctx.preds is not None and (
                getattr(ctx.strategy_mod, "ladder", None) is not None
                or getattr(ctx.strategy_mod, "v2", None) is not None
            ):
                b_dec = orc.make_ablation_decide(
                    ctx.strategy_mod, ctx.preds, ctx.market, kind="baseline_pred", crowd_flow=cf, k_real=ctx.k_real
                )
            else:
                _, b_dec = orc._load_module_and_fn(ctx.strategy_spec)
            r_bot = orc.evaluate_bot(f"{name}:bot", b_dec, ctx.market, **kw)
            r_orc = orc.evaluate_bot(
                f"{name}:oracle",
                orc.make_oracle_decide(ctx.market, mode="full", crowd_flow=cf, k_real=ctx.k_real),
                ctx.market,
                **kw,
            )
            r_taker = (
                orc.evaluate_bot(
                    f"{name}:taker",
                    orc.make_ablation_decide(ctx.strategy_mod, ctx.preds, ctx.market, kind="taker_same_size", crowd_flow=cf, k_real=ctx.k_real),
                    ctx.market,
                    **kw,
                )
                if ctx.preds is not None else None
            )
            r_mm2 = (
                orc.evaluate_bot(
                    f"{name}:2sided_mm",
                    orc.make_ablation_decide(ctx.strategy_mod, ctx.preds, ctx.market, kind="oracle_mm_two_sided", crowd_flow=cf, k_real=ctx.k_real),
                    ctx.market,
                    **kw,
                )
                if ctx.preds is not None else None
            )

        rows.append({
            "scenario": name,
            "crowd_std": c_std,
            "crowd_herd": c_herd,
            "bot_EUR/d": round(r_bot.mean_daily_pnl),
            "taker_EUR/d": round(r_taker.mean_daily_pnl) if r_taker else None,
            "2sidedMM_EUR/d": round(r_mm2.mean_daily_pnl) if r_mm2 else None,
            "oracle_EUR/d": round(r_orc.mean_daily_pnl),
            "bot_cap%": round(100.0 * r_bot.mean_daily_pnl / max(1e-9, r_orc.mean_daily_pnl), 1),
            "bot_vs_taker": round(r_bot.mean_daily_pnl - r_taker.mean_daily_pnl) if r_taker else None,
            "2sided_vs_bot": round(r_mm2.mean_daily_pnl - r_bot.mean_daily_pnl) if r_mm2 else None,
        })

    df = pd.DataFrame(rows)
    heavy = df.iloc[-1]
    summary = {
        "zero_crowd_bot_daily": float(df.iloc[0]["bot_EUR/d"]),
        "heavy_herd_bot_daily": float(heavy["bot_EUR/d"]),
        "heavy_herd_capture_pct": float(heavy["bot_cap%"]),
        "heavy_herd_limit_edge_vs_taker": float(heavy["bot_vs_taker"]) if pd.notna(heavy["bot_vs_taker"]) else None,
        "heavy_herd_2sided_mm_edge": float(heavy["2sided_vs_bot"]) if pd.notna(heavy["2sided_vs_bot"]) else None,
    }

    return PartResult(
        name="crowd",
        title="PART 6 · MULTI-PLAYER CROWD STRESS TEST (Noise & Herding Flow)",
        summary=summary,
        tables={"crowd_scenarios": df},
    )


# ---------------------------------------------------------------------------
# PART 7: Live VM Market Evaluation (SQLite live.sqlite3)
# ---------------------------------------------------------------------------

def eval_live_part(
    db_path: Path | str = orc.DEFAULT_VM_MARKET_DB,
    *,
    start: str | None = None,
    end: str | None = None,
) -> PartResult:
    """Evaluate live team results in VM SQLite against the live Oracle across all parts."""
    live = orc.evaluate_live_db(db_path, start=start, end=end)
    s = live["summary"]
    fc = live.get("fund_corr", {})
    hdf = live.get("hourly", pd.DataFrame())

    comp_rows = []
    for row in s.get("components", []):
        c = row["component"]
        info = fc.get(c, {})
        comp_rows.append({
            "component": c,
            "share%": row["share_pct"],
            "contrib_EUR": round(row["contribution_eur"]),
            "standalone_EUR": round(row["standalone_eur"]),
            "std_EUR": info.get("std_eur"),
            "corr_spread": info.get("corr_spread"),
            "corr_team_mw": info.get("corr_team_mw"),
        })

    tables: dict[str, pd.DataFrame] = {}
    if comp_rows:
        tables["live_fundamentals"] = pd.DataFrame(comp_rows)
    if s.get("vol_regimes"):
        tables["live_volatility"] = pd.DataFrame(s["vol_regimes"])
    if s.get("hour_blocks"):
        tables["live_hour_blocks"] = pd.DataFrame(s["hour_blocks"])

    # Live per-day capture trend (recent 14 settled days)
    if len(hdf):
        g = hdf.groupby("day", sort=True).agg(
            hours=("spread", "count"),
            cap_mw=("cap_mw", "max"),
            avg_abs_sp=("spread", lambda x: float(np.mean(np.abs(x)))),
            oracle_pnl=("oracle_pnl", "sum"),
            team_pnl=("team_pnl", lambda x: float(x.dropna().sum()) if x.notna().any() else float("nan")),
        ).reset_index()
        g["capture%"] = np.where(g["oracle_pnl"] > 0, np.round(100.0 * g["team_pnl"] / g["oracle_pnl"], 1), np.nan)
        g["oracle_pnl"] = g["oracle_pnl"].round(0)
        g["team_pnl"] = g["team_pnl"].round(0)
        g["avg_abs_sp"] = g["avg_abs_sp"].round(1)
        tables["live_recent_days"] = g.tail(14)

    return PartResult(
        name="live",
        title=f"PART 7 · LIVE VM MARKET ORACLE ({live['meta'].get('start')}..{live['meta'].get('end')})",
        summary={**live["meta"], **{k: v for k, v in s.items() if not isinstance(v, list)}},
        tables=tables,
    )
