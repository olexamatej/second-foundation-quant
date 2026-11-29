"""Iterative wind-fix strategies built on current v2rs (one mechanic = one boolean flag in DEFAULTS).

All flags off reproduces exact `bot.strategy_v2rs.decide` ([IDENTICAL]).
Works on both `wind_tail_archive` (549 archive days, DA-curve re-clearing + impact)
and `live_market` (recorded live clearing & settlement prices).
"""

from __future__ import annotations

from copy import deepcopy
from functools import lru_cache
from pathlib import Path
from typing import Any
from unittest.mock import patch

import numpy as np
import pandas as pd

from bot import _v1_core as v1
from bot import _v2_core as v2c
from bot import _v2rb_core as core_b
from bot import strategy_v2 as v2
from bot import strategy_v2r as v2r
from bot import strategy_v2rb as v2rb
from bot import strategy_v2rd as v2rd
from bot import strategy_v2rs as v2rs
from bot import wind_level
from bot.features import DA_WEIGHTS, PROVIDERS
from sf_harness.problems.wind_tail_replay import TIME
from sf_harness.strategies.wind_tail import archive_context

WIND_IDX = tuple(v2c.TARGETS).index("wind")
LIVE_WIND_PARQUET = Path("/tmp/live_wind_fundamentals.parquet")
HOUR = pd.Timedelta(hours=1)
DAY = pd.Timedelta(days=1)


# ---------------------------------------------------------------------------
# Strictly gate-causal realised wind history & fast cached lag lookups
# ---------------------------------------------------------------------------

@lru_cache(maxsize=1)
def _archive_wind_series() -> pd.DataFrame:
    h = v2c.history_frame().dropna(subset=["wind_mw", "wind_da"])
    df = pd.DataFrame({
        "delivery_utc": h.index,
        "delivery_end": h.index + HOUR,
        "wind_mw": h["wind_mw"].to_numpy(float),
        "wind_da": h["wind_da"].to_numpy(float),
        "wind_installed_mw": h["wind_installed_mw"].to_numpy(float),
    })
    for p in PROVIDERS:
        df[f"wind_{p}"] = h[f"wind_{p}"].to_numpy(float)
    return df.sort_values("delivery_utc").reset_index(drop=True)


@lru_cache(maxsize=1)
def _live_wind_series() -> pd.DataFrame:
    if not LIVE_WIND_PARQUET.exists():
        return pd.DataFrame(columns=["delivery_utc", "delivery_end", "wind_mw", "wind_da"])
    df = pd.read_parquet(LIVE_WIND_PARQUET)
    df["delivery_utc"] = pd.to_datetime(df["delivery_utc"], utc=True)
    df["delivery_end"] = pd.to_datetime(df["delivery_end"], utc=True)
    return df.dropna(subset=["wind_mw", "wind_da"]).sort_values("delivery_utc").reset_index(drop=True)


@lru_cache(maxsize=2)
def _full_wind_series(include_live: bool) -> pd.DataFrame:
    arch = _archive_wind_series()
    if not include_live:
        return arch
    live = _live_wind_series()
    if live.empty:
        return arch
    cols = ["delivery_utc", "delivery_end", "wind_mw", "wind_da"] + [f"wind_{p}" for p in PROVIDERS]
    both = pd.concat([arch[cols], live[cols]], ignore_index=True)
    return both.drop_duplicates("delivery_utc", keep="last").sort_values("delivery_utc").reset_index(drop=True)


@lru_cache(maxsize=2)
def _lag_lookup_tables(include_live: bool) -> tuple[pd.Series, pd.Series, pd.Series, pd.Series]:
    """Precomputed daily lookup tables (each indexed by UTC midnight day, strictly causal when indexed by D-1 / D-2)."""
    wh = _full_wind_series(include_live)
    wt = pd.DatetimeIndex(wh["delivery_utc"])
    wday = wt.floor("D")
    werr = (wh["wind_mw"].to_numpy(float) - wh["wind_da"].to_numpy(float)) / 1000.0
    wact = wh["wind_mw"].to_numpy(float) / 1000.0
    s_err = pd.Series(werr, index=wt)
    s_act = pd.Series(wact, index=wt)

    h11 = wt.hour == 11
    err_h11 = s_err[h11].groupby(wday[h11]).last()
    act_h11 = s_act[h11].groupby(wday[h11]).last()
    err_day = s_err.groupby(wday).mean()
    full_idx = pd.date_range(err_day.index.min(), err_day.index.max() + 3 * DAY, freq="D", tz="UTC")
    roll7 = err_day.reindex(full_idx).rolling(7, min_periods=2).mean().shift(2)
    return err_h11, act_h11, err_day, roll7


def _ou_lag_matrix(day_df: pd.DataFrame, include_live: bool) -> np.ndarray:
    """5 strictly gate-causal realised wind persistence features per row of day_df (in GW).

    For delivery day D (gate = D-1 12:00 UTC):
      - err_h11[D-1] uses D-1 11:00..12:00 UTC (delivery_end == gate, settled!)
      - act_h11[D-1] uses D-1 11:00..12:00 UTC (settled!)
      - err_day[D-2] uses D-2 00:00..23:59 UTC (settled!)
      - roll7[D] uses D-8..D-2 (shifted by 2 days, settled!)
    """
    err_h11, act_h11, err_day, roll7 = _lag_lookup_tables(include_live)
    t = pd.DatetimeIndex(pd.to_datetime(day_df["delivery_utc"], utc=True))
    days = t.floor("D")
    hours = t.hour.to_numpy(float)
    dec12 = np.exp(-hours / 12.0)

    d_m1 = days - DAY
    d_m2 = days - 2 * DAY
    v_h11 = d_m1.map(err_h11).to_numpy(float)
    v_d2 = d_m2.map(err_day).to_numpy(float)
    v_r7 = days.map(roll7).to_numpy(float)
    v_act11 = d_m1.map(act_h11).to_numpy(float)

    v_h11 = np.where(np.isfinite(v_h11), v_h11, 0.0)
    v_d2 = np.where(np.isfinite(v_d2), v_d2, 0.0)
    v_r7 = np.where(np.isfinite(v_r7), v_r7, 0.0)
    if "wind_da" in day_df.columns:
        w_da = day_df["wind_da"].to_numpy(float) / 1000.0
    else:
        w_da = sum(wi * day_df[f"wind_{p}"].to_numpy(float) for wi, p in zip(DA_WEIGHTS["wind"], PROVIDERS)) / 1000.0
    v_cont = np.where(np.isfinite(v_act11), (w_da - v_act11) * dec12, 0.0)
    return np.column_stack([v_h11, v_h11 * dec12, v_d2, v_r7, v_cont])


def _wind_design(
    df: pd.DataFrame,
    *,
    extras: bool,
    ou_lags: bool,
    nonlinear_cf: bool,
    include_live_lags: bool,
) -> np.ndarray:
    """Clean wind-only feature matrix for predicting e_wind = (wind_mw - wind_da) / 1000."""
    if "wind_da" not in df.columns:
        da = sum(wi * df[f"wind_{p}"].to_numpy(float) for wi, p in zip(DA_WEIGHTS["wind"], PROVIDERS))
    else:
        da = df["wind_da"].to_numpy(float)
    t = pd.DatetimeIndex(pd.to_datetime(df["delivery_utc"], utc=True))
    h = t.hour.to_numpy()
    cols = [np.eye(24)[h]]

    W = np.column_stack([df[f"wind_{p}"].to_numpy(float) for p in PROVIDERS])
    cols.append((W - da[:, None]) / 1000.0)

    cap = df["wind_installed_mw"].to_numpy(float)
    cf = np.clip(da / np.where(cap > 0, cap, np.nan), 0.0, 1.5)
    cols.append(np.column_stack([cf, cf ** 2]))

    if extras and "wind_rev" in df.columns:
        cols.append((df["wind_rev"].to_numpy(float) / 1000.0)[:, None])

    if ou_lags:
        cols.append(_ou_lag_matrix(df, include_live_lags))

    if nonlinear_cf:
        w_max_vs_da = (W.max(axis=1) - da) / 1000.0
        w_std = W.std(axis=1) / 1000.0
        cf_hi = np.maximum(cf - 0.35, 0.0)
        cf3 = cf ** 3
        nl_cols = [cf_hi, cf3, w_max_vs_da, w_std]
        if extras and all(f"wind_{p}_l1" in df.columns and f"wind_{p}_l9" in df.columns for p in PROVIDERS):
            rev_agree = sum(
                np.sign(df[f"wind_{p}_l1"].to_numpy(float) - df[f"wind_{p}_l9"].to_numpy(float))
                for p in PROVIDERS
            ) / 4.0
            nl_cols.append(rev_agree)
        cols.append(np.column_stack(nl_cols))

    return np.hstack(cols)


@lru_cache(maxsize=1)
def _archive_train_frame() -> pd.DataFrame:
    g = v2c.history_frame().reset_index()
    g = g.dropna(subset=["realised_price_eur_mwh", "day_ahead_price_eur_mwh", "wind_mw", "wind_da"])
    return g.sort_values("delivery_utc").reset_index(drop=True)


@lru_cache(maxsize=64)
def _fitted_clean_wind(
    cutoff_ns: int,
    extras: bool,
    ou_lags: bool,
    nonlinear_cf: bool,
    online_refit: bool,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Walk-forward Ridge for e_wind trained strictly on rows with delivery_end <= cutoff."""
    gate = pd.Timestamp(cutoff_ns, tz="UTC")
    tr_df = _archive_train_frame()
    tr_df = tr_df[tr_df["delivery_utc"] + HOUR <= gate]

    if online_refit and not extras:
        live = _live_wind_series()
        live = live[live["delivery_end"] <= gate]
        if not live.empty:
            last_cap = float(tr_df["wind_installed_mw"].iloc[-1])
            live_aug = live.copy()
            live_aug["wind_installed_mw"] = last_cap
            need_cols = ["delivery_utc", "wind_mw", "wind_da", "wind_installed_mw"] + [f"wind_{p}" for p in PROVIDERS]
            tr_df = pd.concat([tr_df[need_cols], live_aug[need_cols]], ignore_index=True)
            tr_df = tr_df.drop_duplicates("delivery_utc", keep="last").sort_values("delivery_utc").reset_index(drop=True)

    X = _wind_design(tr_df, extras=extras, ou_lags=ou_lags, nonlinear_cf=nonlinear_cf, include_live_lags=online_refit)
    y = (tr_df["wind_mw"].to_numpy(float) - tr_df["wind_da"].to_numpy(float)) / 1000.0
    ok = np.isfinite(X).all(1) & np.isfinite(y)
    lam = 50.0 + (150.0 if ou_lags else 0.0) + (150.0 if nonlinear_cf else 0.0)
    return v1.ridge_fit(X[ok], y[ok], lam)


def _wind_price_per_gw(model: dict) -> float:
    coefficients, _, scale = model["final"]
    return float(coefficients[-1] / scale[-1] * model["c"][WIND_IDX + 1])


def _v2_e_wind_gw(day: pd.DataFrame, model: dict) -> np.ndarray:
    day = v2c.with_da_view(day)
    extras = [name for name in v2c.EXTRA_COLS if name in model["I_names"]]
    feats = v2c.imbalance_features(day, extras)[model["I_names"]].to_numpy()
    return v1.ridge_predict(model["imb"][WIND_IDX], feats)


def _decide_with_flags(
    brief: dict[str, Any],
    spreads: pd.DataFrame,
    params: dict[str, Any],
    is_live: bool,
) -> list[dict[str, Any]]:
    """Run current v2rs (SOLAR=v2rb.SOLAR, wind=False unless wind_daily_level=True) + selected wind-fix flags."""
    clean_wind = bool(params.get("clean_wind_ridge", False))
    ou_lags = bool(params.get("wind_ou_lags", False))
    nl_cf = bool(params.get("wind_nonlinear_cf", False))
    aggr_sell = bool(params.get("wind_aggr_sell", False))
    online_refit = bool(params.get("online_wind_refit", False))
    daily_level = bool(params.get("wind_daily_level", False))

    # Fast exact baseline path when all flags are False -> guaranteed [IDENTICAL] to v2rs.decide
    if not any((clean_wind, ou_lags, nl_cf, aggr_sell, online_refit, daily_level)):
        return v2rs.decide(brief, spreads)

    use_wind_model = clean_wind or ou_lags or nl_cf or online_refit or aggr_sell
    orig_ladder = v2.ladder
    try:
        v2.ladder = v2rs.ladder
        if not v2rd._loaded:
            v2rd.load()
        pred = v2r.predict(brief, spreads, physical_solar=v2rb.SOLAR)
        if pred is None:
            return v2rd.decide(brief, spreads)

        s_drift = v2rb.drift_shift(brief, spreads, pred)
        if v2rb.K == 0.0:
            return v2rd.decide(brief, spreads)

        gate = v2._gate(brief)
        b, n = v2rd.bias(spreads, gate, v2rd._DHAT)
        v2rd.remember(pred, gate)
        if n < v2rd.MIN_HOURS or not np.isfinite(b) or abs(b) > v2rd.MAX_ABS_BIAS:
            b = 0.0

        solar_adj = pred["solar_adjustment"].to_numpy(float) if (v2rb.SOLAR and "solar_adjustment" in pred.columns) else 0.0
        wind_adj = np.zeros(len(pred), dtype=float)
        e_wind_hat = np.zeros(len(pred), dtype=float)

        if daily_level:
            try:
                wind_adj = wind_adj + float(wind_level.spread_adjustment(brief, spreads))
            except (KeyError, TypeError, ValueError, np.linalg.LinAlgError):
                pass

        if use_wind_model:
            day = v2.day_frame(brief, spreads)
            if day is not None:
                t_end = int(v2c.training_arrays()["t"].max()) + 1
                cutoff_v2 = min(int(gate.value), t_end)
                extras = all(c in day.columns and day[c].notna().all() for c in v2c.EXTRA_COLS)
                base_model = v2c.fitted(cutoff_v2, extras, v2.LAM)
                e_old = _v2_e_wind_gw(day, base_model)

                if clean_wind or ou_lags or nl_cf or online_refit:
                    # Monthly quantization on archive (fast & strictly causal), weekly on live online refit
                    if online_refit and is_live:
                        cutoff_w = int((gate.floor("D") - pd.Timedelta(days=gate.dayofweek)).value)
                    else:
                        cutoff_w = int(min(gate.normalize().replace(day=1).value, t_end))
                    w_extras = extras and not (online_refit and is_live)
                    w_mdl = _fitted_clean_wind(cutoff_w, w_extras, ou_lags, nl_cf, online_refit and is_live)
                    Xw = _wind_design(day, extras=w_extras, ou_lags=ou_lags, nonlinear_cf=nl_cf, include_live_lags=is_live)
                    if np.isfinite(Xw).all():
                        e_new = v1.ridge_predict(w_mdl, Xw)
                        e_wind_hat = e_new
                        # Damp delta by 0.6 to match v2's empirical calibration slope (b ~ 0.57)
                        wind_adj = wind_adj + 0.6 * (e_new - e_old) * _wind_price_per_gw(base_model)
                    else:
                        e_wind_hat = e_old
                else:
                    e_wind_hat = e_old

        spread_hat = pred["s_hat"].to_numpy(float) + (s_drift or 0.0) + solar_adj + wind_adj
        pred_adj = pred.assign(s_hat=spread_hat)

        if not aggr_sell:
            return v2rd.book(brief, pred_adj, b)

        lim = brief["order_constraints"]
        lo, hi = lim["price_floor_eur_mwh"], lim["price_cap_eur_mwh"]
        n_ord = int(lim.get("max_orders_per_side_per_product") or 1)
        orders = []
        for idx, (product, r) in enumerate(zip(brief["products"], pred_adj.itertuples(index=False))):
            side = "buy" if r.s_hat > 0 else "sell"
            cap = float(lim.get(f"max_{side}_mw_per_product") or 0.0)
            d_anchor = r.d_hat + b
            if side == "sell" and e_wind_hat[idx] > 0.6:
                d_anchor -= 15.0
            for sd, price, vol in v2.ladder(r.s_hat, d_anchor, cap, n_ord, lo, hi):
                orders.append({"delivery_utc": product, "side": sd, "price_eur_mwh": price, "volume_mw": vol})
        return orders
    finally:
        v2.ladder = orig_ladder


class WindIterV2RS:
    name = "wind_iter_v2rs"
    DEFAULTS = {
        "clean_wind_ridge": False,
        "wind_ou_lags": False,
        "wind_nonlinear_cf": False,
        "wind_aggr_sell": False,
        "online_wind_refit": False,
        "wind_daily_level": False,
    }

    def fit_predict(self, split, params):
        from bot.run import clip

        frame, warm = split.test_df, split.train_df
        is_live = "gate" in frame
        n = (
            max((g.brief["order_constraints"].get("max_orders_per_side_per_product") or 1
                 for g in frame["gate"].iloc[::24]), default=1)
            if is_live
            else max(1, min(10, int(frame["order_count"].iloc[0])))
        )
        actions = np.zeros((len(frame), 2 * n, 3))

        empty_seed = pd.Series(dtype=float, index=pd.DatetimeIndex([], tz="UTC"))
        v2rd._DHAT.clear()
        v2rd._loaded = False
        core_b._live.clear()

        with (
            patch.object(v2rd, "dhat_file", return_value=None),
            patch.object(core_b, "_seed", return_value=empty_seed),
            patch.object(core_b, "live_file", return_value=None, create=True),
        ):
            if is_live:
                for gate in warm["gate"]:
                    _decide_with_flags(deepcopy(gate.brief), gate.spreads.copy(), params, True)
            else:
                warm_sub = warm[warm[TIME].ge(frame[TIME].iloc[0] - pd.Timedelta(days=30))]
                for _, day in warm_sub.groupby(warm_sub[TIME].dt.floor("D"), sort=True):
                    if len(day) == 24:
                        brief, spreads = archive_context(day)
                        _decide_with_flags(brief, spreads, params, False)

            for position in range(0, len(frame), 24):
                day = frame.iloc[position:position + 24]
                if is_live:
                    gate = day["gate"].iloc[0]
                    brief, spreads = deepcopy(gate.brief), gate.spreads.copy()
                else:
                    brief, spreads = archive_context(day)
                product_index = {t: position + h for h, t in enumerate(brief["products"])}
                orders = clip(
                    _decide_with_flags(brief, spreads, params, is_live),
                    brief["order_constraints"],
                    set(brief["products"]),
                )
                used = {}
                for order in orders:
                    row = product_index[order.delivery_utc]
                    slot = used.get(row, 0)
                    actions[row, slot] = (1 if order.side == "buy" else -1, order.price_eur_mwh, order.volume_mw)
                    used[row] = slot + 1
        return actions
