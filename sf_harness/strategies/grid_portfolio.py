"""Offline inference for the frozen modular strategy, with per-component attribution."""

import numpy as np
import pandas as pd

from sf_harness.strategies.grid_fit import TARGET_HATS, _walk, explain_component, gate_feature_cols
from bot.impact import clear
from sf_harness.strategies.grid_market import book


def _reprice_source_changes(original, query, curve_for_day):
    net = sum(sign * original[[f"{kind}_forecaster_{p}" for p in range(1, 5)]].mean(axis=1)
              for kind, sign in (("load", 1), ("solar", -1), ("wind", -1)))
    for name, sign in (("demand_hat", 1), ("solar_hat", -1), ("wind_hat", -1)):
        net += sign * (query[name] - original[name])
    for days in (2, 7):
        values = pd.Series(np.nan, index=query.index)
        for day, block in net.groupby(net.index.normalize()):
            before = day - pd.Timedelta(days=days)
            earlier = block.index - pd.Timedelta(days=days)
            if not earlier.isin(net.index).all():
                continue
            curves = curve_for_day(before)
            for t, delta, (price, supply, demand) in zip(
                    block.index, block.to_numpy() - net.loc[earlier].to_numpy(), curves, strict=True):
                if np.isfinite(delta):
                    level, _ = clear(price, supply + max(-delta, 0), demand + max(delta, 0))
                    values.at[t] = level if np.isfinite(level) else query.price_cap.at[t]
        query[f"merit_shift_{days}d"] = values


def forecast_gate(history, opening, frozen, *, overrides=None, curve_for_day=None):
    """Forecast and quote one UTC delivery day.

    history: fully released hourly panel in the schema of research.grid_model.panel.
    opening: today's 24 rows in that schema, with only gate-known inputs populated.
    frozen: target -> selected feature groups, from frozen.json["groups"].
    overrides: optional named upstream component series with walk-forward values
    for the entire concatenated panel, for isolated transfer experiments.
    curve_for_day: returns 24 published hourly curves for a matured UTC day,
    required when substituting demand, solar or wind into the auction model.
    """
    if set(frozen) != set(TARGET_HATS):
        raise ValueError("The configuration must specify each trained component.")
    overrides = {} if overrides is None else overrides
    if set(overrides) - set(TARGET_HATS):
        raise ValueError("An override must name a modeled target.")
    physical_change = bool(set(overrides) & {"demand_mw", "solar_mw", "wind_mw"})
    if physical_change and curve_for_day is None:
        raise ValueError("A physical substitution requires the mature auction curve lookup.")
    day = opening.index[0].normalize()
    if not opening.index.equals(pd.date_range(day, periods=24, freq="h")) or str(day.tz) != "UTC":
        raise ValueError("Opening must have 24 consecutive UTC delivery hours.")
    if not history.index.is_unique or not history.index.is_monotonic_increasing:
        raise ValueError("Historical rows must be unique and chronologically ordered.")
    gate = opening.gate_utc.iloc[0]
    if not opening.gate_utc.eq(gate).all() or pd.isna(gate) or gate >= day:
        raise ValueError("Expected a single gate before the delivery day.")
    # Remove incomplete history days even if callers supply their partial rows.
    dates = history.index.normalize()
    complete_days = history.index.to_series().groupby(dates).size()
    released = history.loc[dates.isin(complete_days.index[complete_days.eq(24)]) &
                           (dates + pd.Timedelta(days=1) <= gate)]
    clean_opening = opening[[k for k in gate_feature_cols(opening) if k not in TARGET_HATS.values()]]
    raw = pd.concat([released, clean_opening])
    query = raw.copy() if overrides else raw
    attribution = {}
    for target, hat in TARGET_HATS.items():
        nominal = explain_component(raw, target, frozen[target])
        raw[hat] = nominal.prediction
        if target == "da" and physical_change:
            _reprice_source_changes(raw, query, curve_for_day)
        parts = _walk(raw, target, frozen[target], explain=True, query=query) if overrides else nominal
        query[hat] = parts.prediction
        if overrides and target in overrides:
            replacement = overrides[target].reindex(raw.index)
            if not np.isfinite(replacement).all():
                raise ValueError(f"Incomplete override for {target}")
            query[hat] = replacement
            parts["external_correction"] = replacement - parts.prediction
            parts["prediction"] = replacement
        attribution[target] = parts.loc[opening.index]
    errors = released[["da", "settlement"]] - query.loc[released.index, ["da_hat", "settlement_hat"]].to_numpy()
    def by_hour(column):
        return errors[column].to_numpy().reshape(-1, 24)

    limits = {
        "max_buy_mw_per_product": float(opening.buy_cap.iloc[0]),
        "max_sell_mw_per_product": float(opening.sell_cap.iloc[0]),
        "price_floor_eur_mwh": float(opening.price_floor.iloc[0]),
        "price_cap_eur_mwh": float(opening.price_cap.iloc[0]),
        "max_orders_per_side_per_product": 1,
    }
    brief = {"products": opening.index.strftime("%Y-%m-%dT%H:%M:%SZ").tolist(), "order_constraints": limits}
    day_panel = query.loc[opening.index]
    orders = book(brief, day_panel.da_hat, day_panel.settlement_hat, by_hour("da"), by_hour("settlement"))
    return orders, day_panel[list(TARGET_HATS.values())], attribution
