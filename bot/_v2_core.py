"""v2 core: v1 features + the discovery structural model (research/discovery.md, bot/features.py).

Structure: realised − DA is a linear imbalance price,
    spread ≈ c0 + Σ_tech c_tech · (actual_tech − DA view_tech),   DA view = DA_WEIGHTS blend of provider runs.
So v2 predicts each technology's imbalance e_tech from gate information (ridge, walk-forward), maps it to a
structural spread with c fitted on realised imbalances in the training window, and lets a final ridge combine
that with v1's features (hour dummies, tightness, trailing spreads).

Pure functions; inputs are DataFrames keyed by delivery_utc.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from bot import _v1_core as v1
from bot.features import DA_WEIGHTS, PROVIDERS, da_blend

TECHS = ("solar", "wind", "load")
# imbalance targets: actual − DA view (thermal: available − announced)
TARGETS = {"solar": ("solar_mw", "solar_da"), "wind": ("wind_mw", "wind_da"), "load": ("demand_mw", "load_da"),
           "thermal": ("thermal_available_mw", "thermal_announced_mw")}
EXTRA_COLS = ("solar_rev", "wind_rev", "load_rev", "returning_outage_mw")  # need forecasts / notices feeds


def imbalance_features(df: pd.DataFrame, extras) -> pd.DataFrame:
    """Gate-time drivers of each technology's imbalance vs the DA view.

    Provider runs minus the DA blend (the 'best provider vs market' signal), DA-view level relative to
    installed capacity, hour dummies, and, when the forecasts/notices feeds are available, the last-run
    revision of the DA view and the MW of outages announced to end by each hour.
    """
    t = pd.to_datetime(df["delivery_utc"], utc=True)
    h = t.dt.hour.to_numpy()
    blend = da_blend(df) if "solar_da" not in df.columns else df[["solar_da", "wind_da", "load_da"]]
    out = {f"h{k}": (h == k).astype(float) for k in range(24)}
    for tech in TECHS:
        da = blend[f"{tech}_da"].to_numpy()
        for p in PROVIDERS:
            out[f"{tech}_{p}_vs_da"] = (df[f"{tech}_{p}"].to_numpy() - da) / 1000.0
        cap = df[f"{tech}_installed_mw"].to_numpy() if tech != "load" else np.full(len(df), 30000.0)
        out[f"{tech}_da_cf"] = da / cap
        out[f"{tech}_da_cf2"] = (da / cap) ** 2
    out["thermal_announced"] = df["thermal_announced_mw"].to_numpy() / 1000.0
    for c in (EXTRA_COLS if extras is True else tuple(extras or ())):
        out[c] = df[c].to_numpy() / 1000.0
    return pd.DataFrame(out, index=df.index)


def with_da_view(df: pd.DataFrame) -> pd.DataFrame:
    if "solar_da" in df.columns:
        return df
    return df.join(da_blend(df))


def fit_structural(train: pd.DataFrame, lam: float, extras: bool) -> dict:
    """Imbalance ridge per technology + OLS of spread on realised imbalances (both on `train` only)."""
    train = with_da_view(train)
    X = imbalance_features(train, extras).to_numpy()
    models, E = {}, []
    for tech, (act, view) in TARGETS.items():
        e = (train[act] - train[view]).to_numpy() / 1000.0
        models[tech] = v1.ridge_fit(X, e, lam)
        E.append(e)
    E = np.column_stack([np.ones(len(train))] + E)
    c, *_ = np.linalg.lstsq(E, train["spread_eur_mwh"].to_numpy(), rcond=None)
    return {"models": models, "c": c, "extras": extras}


def predict_structural(model: dict, df: pd.DataFrame) -> pd.DataFrame:
    """Per row: predicted imbalance per technology (GW) and the structural spread s_struct (EUR/MWh)."""
    df = with_da_view(df)
    X = imbalance_features(df, model["extras"]).to_numpy()
    out = pd.DataFrame(index=df.index)
    s = np.full(len(df), model["c"][0])
    for i, tech in enumerate(TARGETS):
        e = v1.ridge_predict(model["models"][tech], X)
        out[f"e_{tech}"] = e
        s = s + model["c"][i + 1] * e
    out["s_struct"] = s
    return out


def final_features(df: pd.DataFrame, s_struct: np.ndarray) -> pd.DataFrame:
    """v1 features + the structural spread as one more column."""
    F = v1.features(df, v1.providers(df.columns))
    F["s_struct"] = s_struct
    return F
