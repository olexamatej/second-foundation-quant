"""v2 core: v1 features + the discovery structural model (research/discovery.md, bot/features.py).

Structure: realised − DA is a linear imbalance price,
    spread ≈ c0 + Σ_tech c_tech · (actual_tech − DA view_tech),   DA view = DA_WEIGHTS blend of provider runs.
So v2 predicts each technology's imbalance e_tech from gate information (ridge, walk-forward), maps it to a
structural spread with c fitted on realised imbalances in the training window, and lets a final ridge combine
that with v1's features (hour dummies, tightness, trailing spreads).

Pure functions; inputs are DataFrames keyed by delivery_utc.
"""

from __future__ import annotations

from functools import lru_cache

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


# ---------- live/backtest glue (cached here: bot/run.py reloads only the strategy module) ----------

def _archive():
    files = sorted((v1.ROOT / "data" / "history").glob("*/prices_hourly/*.parquet"))
    return max({f.parents[1] for f in files}, key=lambda p: p.stat().st_mtime)


@lru_cache(maxsize=1)
def history_frame() -> pd.DataFrame:
    """bot/features.gate_frame over the newest archive (gate-known columns + outcomes), index delivery_utc.

    Every gate-known column is built as of that day's gate (runs issued before it, notices published before
    it), so a historical day's row equals what the live feeds would have given at its gate.
    """
    from bot.features import gate_frame

    return gate_frame(_archive())


@lru_cache(maxsize=1)
def training_arrays() -> dict:
    """Finished rows: delivery ns, v1 features, imbalance features (with extras last), targets."""
    g = history_frame().reset_index()
    g = g.dropna(subset=["realised_price_eur_mwh", "day_ahead_price_eur_mwh"]).reset_index(drop=True)
    days = g["delivery_utc"].dt.floor("D")
    rec = v1.recent_spreads(pd.DataFrame({"delivery_utc": g["delivery_utc"], "spread": g["spread_eur_mwh"]}), days)
    g = g.merge(rec, on="delivery_utc", how="left")
    F = v1.features(g, v1.providers(g.columns))
    I = imbalance_features(g, True)
    E = np.column_stack([(g[a] - g[b]).to_numpy() / 1000.0 for a, b in TARGETS.values()])
    ok = np.isfinite(I.to_numpy()).all(1) & np.isfinite(E).all(1) & np.isfinite(F.to_numpy()).all(1)
    return {"t": g["delivery_utc"].astype("int64").to_numpy()[ok], "F": F.to_numpy()[ok], "F_names": list(F.columns),
            "I": I.to_numpy()[ok], "I_names": list(I.columns), "E": E[ok],
            "s": g["spread_eur_mwh"].to_numpy()[ok], "d": g["day_ahead_price_eur_mwh"].to_numpy()[ok]}


@lru_cache(maxsize=8)
def fitted(cutoff_ns: int, extras: bool, lam: float) -> dict:
    """v2 models on finished rows with delivery_utc < cutoff: imbalance ridges, c, final spread ridge, DA ridge."""
    a = training_arrays()
    tr = a["t"] < cutoff_ns
    cols = [i for i, n in enumerate(a["I_names"]) if extras or n not in EXTRA_COLS]
    I, E, F = a["I"][tr][:, cols], a["E"][tr], a["F"][tr]
    imb = [v1.ridge_fit(I, E[:, k], lam) for k in range(E.shape[1])]
    c, *_ = np.linalg.lstsq(np.column_stack([np.ones(len(E)), E]), a["s"][tr], rcond=None)
    s_struct = c[0] + sum(c[k + 1] * v1.ridge_predict(m, I) for k, m in enumerate(imb))
    final = v1.ridge_fit(np.column_stack([F, s_struct]), a["s"][tr], lam)
    da = v1.ridge_fit(F, a["d"][tr], lam)
    return {"imb": imb, "c": c, "final": final, "da": da, "F_names": a["F_names"],
            "I_names": [a["I_names"][i] for i in cols]}


def predict(model: dict, day: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    """(s_hat, d_hat) per row of a day frame (outlook columns, optional extras, recent_*)."""
    I = imbalance_features(with_da_view(day), [c for c in EXTRA_COLS if c in model["I_names"]])
    I = I.reindex(columns=model["I_names"]).to_numpy()
    F = v1.features(day, v1.providers(day.columns)).reindex(columns=model["F_names"]).to_numpy()
    if not (np.isfinite(I).all() and np.isfinite(F).all()):
        raise ValueError("v2 features incomplete")
    s_struct = model["c"][0] + sum(model["c"][k + 1] * v1.ridge_predict(m, I) for k, m in enumerate(model["imb"]))
    return v1.ridge_predict(model["final"], np.column_stack([F, s_struct])), v1.ridge_predict(model["da"], F)


def extras_from_feeds(products, outlook: pd.DataFrame, forecast_rows, notice_rows) -> pd.DataFrame:
    """EXTRA_COLS for one day from the live feeds (get_forecasts / get_outage_notices rows), as gate_frame builds them."""
    from bot.features import gate_inputs

    X = gate_inputs(products, forecast_rows, notice_rows)
    da = da_blend(outlook)
    out = pd.DataFrame(index=X.index)
    for tech in TECHS:
        da_l9 = sum(w * X[f"{tech}_{p}_l9"] for w, p in zip(DA_WEIGHTS[tech], PROVIDERS))
        out[f"{tech}_rev"] = da[f"{tech}_da"].to_numpy() - da_l9.to_numpy()
    out["returning_outage_mw"] = X["returning_outage_mw"].to_numpy()
    return out


@lru_cache(maxsize=8)
def fitted_disc(cutoff_ns: int) -> dict:
    """Discovery's structural model (bot/features.fit_struct_model) on finished rows before cutoff."""
    from bot.features import fit_struct_model

    h = history_frame()
    return fit_struct_model(h[(h.index.astype("int64") < cutoff_ns) & h["spread_eur_mwh"].notna()])


def predict_disc(model: dict, day: pd.DataFrame) -> np.ndarray:
    from bot.features import predict_spread

    X = with_da_view(day.drop(columns=[c for c in ("solar_da", "wind_da", "load_da") if c in day.columns]))
    X = X.assign(hour=pd.to_datetime(day["delivery_utc"], utc=True).dt.hour.to_numpy())
    s = predict_spread(model, X)["spread_hat"].to_numpy()
    if not np.isfinite(s).all():
        raise ValueError("disc inputs incomplete")
    return s
