"""Gate-time price features and a paired-error auction order policy."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


# The upper end of the predeclared combined self-impact stress range, in
# EUR/MWh per MW. Apply it to both the fill threshold and spread conservatively.
_SELF_IMPACT = 0.028
_MIN_MW = 5.0


def _column(x: pd.DataFrame, name: str) -> pd.Series:
    if name in x:
        values = pd.to_numeric(x[name], errors="coerce").astype(float)
        return values.where(np.isfinite(values))
    return pd.Series(np.nan, index=x.index)


def _ratio(numerator: pd.Series, denominator: pd.Series) -> pd.Series:
    return numerator.div(denominator.where(denominator > 0))


def specs(x: pd.DataFrame) -> dict[str, tuple[np.ndarray, dict[str, pd.DataFrame]]]:
    """Return each price's D-2 anchor and its separately selectable gate feature groups."""
    utc = pd.DatetimeIndex(pd.to_datetime(x.index, utc=True))
    day = utc.normalize()
    hour = utc.hour.to_numpy()
    annual_phase = 2 * np.pi * (utc.dayofyear.to_numpy() - 1) / 365.25
    weekend = utc.dayofweek.to_numpy() >= 5

    def frame(**columns) -> pd.DataFrame:
        return pd.DataFrame(columns, index=x.index)

    def anomaly(values: pd.Series) -> pd.Series:
        return values - values.groupby(day, sort=False).transform("mean")

    gate_times = pd.Series(utc, index=x.index)
    consecutive_hours = gate_times.groupby(day, sort=False).diff().eq(pd.Timedelta(hours=1))

    def ramp(values: pd.Series) -> pd.Series:
        return values.groupby(day, sort=False).diff().where(consecutive_hours)

    calendar = frame(
        **{f"hour_{h:02d}": hour == h for h in range(1, 24)},
        weekend=weekend,
        annual_sin=np.sin(annual_phase),
        annual_cos=np.cos(annual_phase),
    )
    providers = {
        kind: frame(**{
            f"forecaster_{p}": _column(x, f"{kind}_forecaster_{p}") for p in range(1, 5)
        })
        for kind in ("load", "solar", "wind")
    }
    consensus = {kind: model.median(axis=1) for kind, model in providers.items()}
    demand = _column(x, "demand_hat").fillna(consensus["load"])
    solar = _column(x, "solar_hat").fillna(consensus["solar"])
    wind = _column(x, "wind_hat").fillna(consensus["wind"])
    nuclear = _column(x, "nuclear_hat")
    thermal = _column(x, "thermal_announced_mw")
    fossil_capacity = _column(x, "other_thermal_hat").fillna((thermal - nuclear).clip(lower=0))
    residual_load = demand - solar - wind
    fossil_requirement = residual_load - nuclear
    fossil_utilization = _ratio(fossil_requirement, fossil_capacity)
    total_thermal_utilization = _ratio(residual_load, thermal)
    # Fuel conversions are engineering reference points for CCGT and coal
    # units. Efficiencies are electrical output per thermal input, and CO2
    # factors are tonnes per MWh of thermal input.
    carbon = _column(x, "co2")
    gas_cost = (_column(x, "gas") + 0.20 * carbon) / 0.50
    coal_cost = (_column(x, "coal") + 0.34 * carbon) / 0.40
    cheaper_fossil_cost = np.minimum(gas_cost, coal_cost)
    fuel_cost_gap = (gas_cost - coal_cost).abs()

    da_lag = _column(x, "da_lag2d")
    settlement_lag = _column(x, "settlement_lag2d")
    lagged_basis = settlement_lag - da_lag
    provider_spread = {kind: model.std(axis=1) for kind, model in providers.items()}
    forecast_disagreement = frame(
        load_provider_sd_mw=provider_spread["load"],
        solar_provider_sd_mw=provider_spread["solar"],
        wind_provider_sd_mw=provider_spread["wind"],
        load_consensus_correction_mw=demand - consensus["load"],
        solar_consensus_correction_mw=solar - consensus["solar"],
        wind_consensus_correction_mw=wind - consensus["wind"],
    )
    groups = {
        "calendar": calendar,
        "renewable_displacement": frame(
            demand_mw=demand,
            residual_load_mw=residual_load,
            residual_load_squared=residual_load * residual_load.abs(),
            solar_share=_ratio(solar, demand),
            wind_share=_ratio(wind, demand),
            solar_capacity_factor=_ratio(solar, _column(x, "solar_installed_mw")),
            wind_capacity_factor=_ratio(wind, _column(x, "wind_installed_mw")),
        ),
        "nuclear_baseload": frame(
            nuclear_mw=nuclear,
            nuclear_demand_share=_ratio(nuclear, demand),
            nuclear_share_x_residual_load=_ratio(nuclear, demand) * residual_load,
        ),
        "fossil_scarcity": frame(
            fossil_requirement_mw=fossil_requirement,
            fossil_headroom_mw=fossil_capacity - fossil_requirement,
            fossil_utilization=fossil_utilization,
            excess_fossil_requirement_mw=(fossil_requirement - fossil_capacity).clip(lower=0),
            fossil_utilization_squared=fossil_utilization.clip(lower=0).pow(2),
            total_thermal_utilization=total_thermal_utilization,
        ),
        "fuel_merit": frame(
            gas_reference_cost_eur_mwh=gas_cost,
            coal_reference_cost_eur_mwh=coal_cost,
            cheaper_reference_cost_eur_mwh=cheaper_fossil_cost,
            fuel_cost_gap_x_fossil_utilization=fuel_cost_gap * fossil_utilization.clip(lower=0),
        ),
        "intraday_shape": frame(
            residual_load_ramp_mw=ramp(residual_load),
            solar_ramp_mw=ramp(solar),
            wind_ramp_mw=ramp(wind),
            residual_load_daily_anomaly_mw=anomaly(residual_load),
            fossil_requirement_daily_anomaly_mw=anomaly(fossil_requirement),
        ),
        "forecast_disagreement": forecast_disagreement,
        # Past clearing prices reflect bidding and system fundamentals together.
        "lagged_market": frame(
            lagged_da_daily_mean_eur_mwh=da_lag.groupby(day, sort=False).transform("mean"),
            lagged_da_daily_anomaly_eur_mwh=anomaly(da_lag),
            lagged_da_ramp_eur_mwh=ramp(da_lag),
        ),
    }
    settlement_groups = {
        **groups,
        "auction_settlement_basis": frame(
            lagged_basis_eur_mwh=lagged_basis,
            lagged_basis_daily_anomaly_eur_mwh=anomaly(lagged_basis),
            load_disagreement_x_thermal_utilization=provider_spread["load"] * total_thermal_utilization,
            renewable_disagreement_x_thermal_utilization=(provider_spread["wind"] + provider_spread["solar"])
            * total_thermal_utilization,
        ),
    }
    return {
        "da": (da_lag.fillna(0).to_numpy(dtype=float), groups),
        "settlement": (settlement_lag.fillna(0).to_numpy(dtype=float), settlement_groups),
    }


@dataclass(frozen=True)
class _Quote:
    limit: float
    volume: float
    conservative_profit: float


def _prefix_moments(values: np.ndarray, order: np.ndarray, counts: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Mean and standard error across the historical days in each fill set."""
    center = values.mean()
    ordered = values[order] - center
    mean = np.cumsum(ordered)[counts - 1] / counts
    sum_squares = np.cumsum(ordered * ordered)[counts - 1]
    variance = (sum_squares - counts * mean**2) / (counts - 1)
    return mean + center, np.sqrt(np.maximum(variance, 0) / counts)


def _quote(auction: np.ndarray, settlement: np.ndarray, sign: int,
           floor: float, ceiling: float, cap_mw: float) -> _Quote | None:
    if cap_mw < _MIN_MW:
        return None
    signed_auction = sign * auction
    order = np.argsort(signed_auction)
    sorted_auction = signed_auction[order]
    # A price limit commits to every fill at tied auction prices. Require at
    # least sqrt(n) historical days in a fill set to avoid pricing from tails
    # with little support as the number of candidate limits grows.
    counts = np.flatnonzero(np.r_[np.diff(sorted_auction) > 0, True]) + 1
    counts = counts[counts >= max(2, int(np.ceil(np.sqrt(len(auction)))))]
    cutoff = sorted_auction[counts - 1]
    mean_spread, spread_error = _prefix_moments(sign * (settlement - auction), order, counts)
    mean_settlement, settlement_error = _prefix_moments(sign * settlement, order, counts)
    edge = mean_spread - spread_error
    fair_limit = mean_settlement - settlement_error
    low, high = (floor, ceiling) if sign == 1 else (-ceiling, -floor)
    min_volume = np.maximum(_MIN_MW, (low - cutoff) / _SELF_IMPACT)
    max_volume = np.minimum(cap_mw, (np.minimum(high, fair_limit) - cutoff) / _SELF_IMPACT)
    # Maximize P(fill) * volume * (edge - K * volume). A filled order at
    # its limit must also beat the conservative conditional settlement value.
    volume = np.minimum(np.maximum(edge / (2 * _SELF_IMPACT), min_volume), max_volume)
    profit = counts / len(auction) * volume * (edge - _SELF_IMPACT * volume)
    profit = np.where(max_volume >= min_volume, profit, 0)
    best = int(np.argmax(profit))
    if not profit[best] > 0:
        return None
    limit = sign * (cutoff[best] + _SELF_IMPACT * volume[best])
    return _Quote(float(np.clip(limit, floor, ceiling)), float(volume[best]), float(profit[best]))


def book(brief: dict, da: np.ndarray, settlement: np.ndarray,
         price_errors: np.ndarray, settlement_errors: np.ndarray) -> list[dict]:
    """Quote from paired, gate-available, out-of-sample actual-minus-forecast errors by UTC hour."""
    constraints = brief["order_constraints"]
    if not constraints.get("max_orders_per_side_per_product", 1):
        return []
    floor = float(constraints["price_floor_eur_mwh"])
    ceiling = float(constraints["price_cap_eur_mwh"])
    if not np.isfinite([floor, ceiling]).all() or floor > ceiling:
        return []
    buy_cap = float(constraints.get("max_buy_mw_per_product") or 0)
    sell_cap = float(constraints.get("max_sell_mw_per_product") or 0)
    auction_errors = np.asarray(price_errors, dtype=float).reshape(-1, 24)
    realized_errors = np.asarray(settlement_errors, dtype=float).reshape(-1, 24)
    orders = []
    for delivery, expected_da, expected_settlement in zip(brief["products"], da, settlement, strict=True):
        if not np.isfinite([expected_da, expected_settlement]).all():
            continue
        hour = pd.to_datetime(delivery, utc=True).hour
        paired = np.isfinite(auction_errors[:, hour]) & np.isfinite(realized_errors[:, hour])
        if paired.sum() < 2:
            continue
        auction = expected_da + auction_errors[paired, hour]
        realized = expected_settlement + realized_errors[paired, hour]
        buy = _quote(auction, realized, 1, floor, ceiling, buy_cap)
        sell = _quote(auction, realized, -1, floor, ceiling, sell_cap)
        if buy is not None and sell is not None and buy.limit >= sell.limit:
            if buy.conservative_profit >= sell.conservative_profit:
                sell = None
            else:
                buy = None
        for side, quote in (("buy", buy), ("sell", sell)):
            if quote is not None:
                orders.append({
                    "delivery_utc": delivery,
                    "side": side,
                    "price_eur_mwh": quote.limit,
                    "volume_mw": quote.volume,
                })
    return orders
