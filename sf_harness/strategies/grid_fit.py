"""Day-ahead component forecasts with daily expanding fits and additive explanations."""

import numpy as np
import pandas as pd

from sf_harness.strategies import grid_demand, grid_market, grid_supply


TARGET_HATS = {
    "demand_mw": "demand_hat", "solar_mw": "solar_hat", "wind_mw": "wind_hat",
    "nuclear_offer_mw": "nuclear_hat", "other_thermal_mw": "other_thermal_hat",
    "fossil_cleared_mw": "fossil_hat", "flex_cleared_mw": "flex_hat",
    "da": "da_hat", "settlement": "settlement_hat",
}
_GATE = {
    *(f"{kind}_forecaster_{i}" for kind in ("load", "solar", "wind") for i in range(1, 5)),
    "solar_installed_mw", "wind_installed_mw", "thermal_announced_mw",
    "buy_cap", "sell_cap", "price_floor", "price_cap", "gate_utc",
    "nuclear_outage_mw", "gas_outage_mw", "coal_outage_mw", "other_outage_mw",
    "gas", "coal", "co2", "merit_shift_2d", "merit_shift_7d", *TARGET_HATS.values(),
}


def gate_feature_cols(x):
    return [name for name in x if name in _GATE]


def _view(x):
    gate = x[gate_feature_cols(x)].copy()
    # D-2 is the last fully settled day at the simulated D-1 gate.
    mature = x.index - pd.Timedelta(days=2)
    for kind, source in (("demand", "load"), ("solar", "solar"), ("wind", "wind")):
        forecast = gate[[f"{source}_forecaster_{i}" for i in range(1, 5)]].mean(axis=1)
        error = x[f"{kind}_mw"] - forecast
        gate[f"{kind}_error_lag2d"] = error.reindex(mature).to_numpy()
    for target in ("da", "settlement", "nuclear_offer_mw", "flex_cleared_mw", "fossil_cleared_mw"):
        gate[f"{target.removesuffix('_mw')}_lag2d"] = x[target].reindex(mature).to_numpy()
    return gate


def _dispatch(g, target):
    residual = g.demand_hat - g.solar_hat - g.wind_hat - g.nuclear_hat
    headroom = g.other_thermal_hat - residual
    fuel = g[["gas", "coal", "co2", "gas_outage_mw", "coal_outage_mw"]]
    # With no released labels the merit-order balance anchors fossil uptake.
    anchor = residual.clip(lower=0).to_numpy() if target == "fossil_cleared_mw" else np.zeros(len(g))
    lag = g[target.removesuffix("_mw") + "_lag2d"]
    base = np.where(lag.notna(), lag, anchor)
    groups = {
        "system_balance": np.column_stack((np.ones(len(g)), residual, headroom, np.maximum(-headroom, 0))),
        "solar_controls": np.column_stack((g.demand_hat, g.wind_hat, g.nuclear_hat, g.other_thermal_hat)),
        "solar_displacement": np.column_stack((g.solar_hat, g.solar_hat * (residual > 0))),
        "fuel_and_outages": fuel,
        "auction_memory": np.column_stack((lag, g.da_lag2d, g.settlement_lag2d)),
    }
    if target == "flex_cleared_mw":
        groups["demand_response"] = np.column_stack((g.demand_hat, g.da_lag2d,
                                                    g.da_lag2d * g.demand_hat))
    return np.asarray(base), groups


def specs_for(x, target):
    g = _view(x)
    if target == "demand_mw":
        return grid_demand.specs(g)[target]
    if target in ("solar_mw", "wind_mw", "nuclear_offer_mw", "other_thermal_mw"):
        return grid_supply.specs(g)[target]
    if target in ("flex_cleared_mw", "fossil_cleared_mw"):
        return _dispatch(g, target)
    base, blocks = grid_market.specs(g)[target]
    blocks["cleared_quantities"] = g[["fossil_hat", "flex_hat"]]
    blocks["repriced_mature_curves"] = g[["merit_shift_2d", "merit_shift_7d"]].sub(g["da_lag2d"], axis=0)
    if target == "settlement":
        blocks["current_auction_and_basis"] = np.column_stack((
            g.da_hat - g.da_lag2d, g.da_hat, g.settlement_lag2d - g.da_lag2d))
    return base, blocks


def _bounds(x, target):
    if target == "da":
        return x.price_floor, x.price_cap
    if target == "settlement":
        return -np.inf, np.inf
    if target in ("solar_mw", "wind_mw"):
        cap = x[target.replace("_mw", "_installed_mw")].fillna(np.inf).clip(lower=0)
        return 0, cap
    return 0, np.inf


def _walk(x, target, groups, explain=False, query=None):
    base, spec = specs_for(x, target)
    base = np.nan_to_num(np.asarray(base, dtype=float), nan=0.0)
    pred = base.copy()
    pieces = {"anchor": base} if explain else {}
    if groups:
        matrices = {k: np.asarray(spec[k], dtype=float).reshape(len(x), -1) for k in groups}
        X = np.column_stack(list(matrices.values()))
        X = np.where(np.isfinite(X), X, 0.0)
        # query changes today's features only; all coefficient updates continue
        # to use the actual historical panel and its original inputs.
        test_base, test_spec = (base, spec) if query is None else specs_for(query, target)
        Q = X if query is None else np.column_stack([
            np.asarray(test_spec[k], dtype=float).reshape(len(x), -1) for k in groups])
        if query is not None:
            Q = np.where(np.isfinite(Q), Q, 0.0)
            pred = np.nan_to_num(test_base).copy()
            if explain:
                pieces["anchor"] = pred.copy()
        y = x[target].to_numpy(dtype=float) - base
        n_features = X.shape[1]
        gram = np.zeros((n_features, n_features))
        cross = np.zeros(n_features)
        count = 0
        boundaries = np.r_[0, np.flatnonzero(np.diff(x.index.normalize().asi8)) + 1, len(x)]
        days = x.index[boundaries[:-1]].normalize()
        sums_end = 0
        offsets = np.r_[0, np.cumsum([m.shape[1] for m in matrices.values()])]
        if explain:
            pieces.update({k: np.zeros(len(x)) for k in groups})
        for i, day in enumerate(days):
            while sums_end < i and days[sums_end] <= day - pd.Timedelta(days=2):
                block = slice(boundaries[sums_end], boundaries[sums_end + 1])
                valid = np.isfinite(y[block])
                xb, yb = X[block][valid], y[block][valid]
                gram += xb.T @ xb
                cross += xb.T @ yb
                count += len(yb)
                sums_end += 1
            if not count:
                continue
            # Standardize each column to historical root-mean-square. One
            # unit of prior precision shrinks toward the physical anchor and
            # resolves identical provider/interaction columns.
            scale = np.sqrt(np.diag(gram) / count)
            scale = np.where(scale > 0, scale, 1.0)
            normalized = gram / scale[:, None] / scale
            coef = np.linalg.solve(normalized + np.eye(n_features), cross / scale) / scale
            block = slice(boundaries[i], boundaries[i + 1])
            pred[block] += Q[block] @ coef
            if explain:
                for k, lo, hi in zip(groups, offsets[:-1], offsets[1:], strict=True):
                    pieces[k][block] = Q[block, lo:hi] @ coef[lo:hi]
    elif query is not None:
        pred = np.nan_to_num(specs_for(query, target)[0])
        if explain:
            pieces["anchor"] = pred.copy()
    bounded = np.clip(pred, *_bounds(x if query is None else query, target))
    if explain:
        return pd.DataFrame({**pieces, "physical_bound": bounded - pred, "prediction": bounded}, index=x.index)
    return np.asarray(bounded)


def predict_component(x, target, groups):
    return _walk(x, target, groups)


def explain_component(x, target, groups):
    return _walk(x, target, groups, explain=True)


def counterfactual_component(x, target, groups, query):
    """Forecast changed gate inputs with the same separately fitted daily coefficients."""
    if not x.index.equals(query.index):
        raise ValueError("Counterfactual and original delivery hours must align.")
    return _walk(x, target, groups, query=query)
