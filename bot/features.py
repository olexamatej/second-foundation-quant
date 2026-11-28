"""Gate-known features from the historical download, built without look-ahead.

Every function except `load_category` is pure: it takes DataFrames and returns DataFrames.
Hourly rows are keyed by `delivery_utc` (aware UTC, product start). Columns known at the gate
(12:00 UTC D-1) are separated from outcomes (`OUTCOME_COLS`), which are ex post.

See research/discovery.md for the evidence behind the constants below.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

PROVIDERS = ("forecaster_1", "forecaster_2", "forecaster_3", "forecaster_4")
TECHS = ("solar", "wind", "load")
RUN_LEADS_H = (17, 9, 1)  # providers issue runs this many hours before the gate

# Weights with which the zero-team DA auction blends the providers' latest runs (OLS on
# day_ahead_curves: supply bid at <= 0 EUR = blend(solar) + blend(wind), R2 = 1.0000, RMSE 13 MW;
# inflexible demand = mean of the four load forecasts, RMSE 49 MW).
DA_WEIGHTS = {
    "solar": (0.366, 0.069, 0.377, 0.188),
    "wind": (0.664, 0.212, 0.054, 0.070),
    "load": (0.25, 0.25, 0.25, 0.25),
}
# Realised - DA per MW of system long position (realised renewables + thermal - load vs the DA view).
SPREAD_PER_MW = {"solar": -0.0195, "wind": -0.0191, "load": 0.0211, "thermal": -0.0100}

OUTCOME_COLS = (
    "day_ahead_price_eur_mwh", "realised_price_eur_mwh", "spread_eur_mwh", "day_ahead_volume_mw",
    "solar_mw", "wind_mw", "demand_mw", "thermal_available_mw",
)


def load_category(history_dir: str | Path, category: str) -> pd.DataFrame:
    """All monthly parquet files of one category, concatenated (I/O edge)."""
    files = sorted(Path(history_dir).glob(f"{category}/*.parquet"))
    return pd.concat([pd.read_parquet(f) for f in files], ignore_index=True)


def da_blend(outlook: pd.DataFrame) -> pd.DataFrame:
    """The auction's own view of solar, wind and load from the gate outlook (provider columns)."""
    out = pd.DataFrame(index=outlook.index)
    for tech, w in DA_WEIGHTS.items():
        out[f"{tech}_da"] = sum(wi * outlook[f"{tech}_{p}"] for wi, p in zip(w, PROVIDERS))
    return out


def forecast_runs_hourly(forecasts: pd.DataFrame) -> pd.DataFrame:
    """Hourly mean of every provider run, wide: `<tech>_<provider>_l<lead>` for lead in RUN_LEADS_H.

    The lead is hours between the run's issue time and its delivery day's gate (12:00 UTC D-1),
    so every run used here was issued before that gate.
    """
    f = forecasts.copy()
    gate = f["value_date_utc"].dt.floor("D") - pd.Timedelta(hours=12)
    f["lead"] = ((gate - f["create_date_utc"]) / pd.Timedelta(hours=1)).round().astype(int)
    f = f[f["lead"].isin(RUN_LEADS_H)]
    f["delivery_utc"] = f["value_date_utc"].dt.floor("h")
    g = f.groupby(["delivery_utc", "technology", "forecaster", "lead"])["value_mw"].mean()
    w = g.unstack(["technology", "forecaster", "lead"])
    w.columns = [f"{t}_{p}_l{lead}" for t, p, lead in w.columns]
    return w.sort_index()


def notices_as_of(notices: pd.DataFrame, cutoff: pd.Timestamp) -> pd.DataFrame:
    """Latest published version per event as of `cutoff` (select the version before filtering)."""
    known = notices[notices["published_utc"] <= cutoff]
    return known.sort_values("version").groupby("event_id", as_index=False).tail(1)


def notice_unavailable_hourly(notices: pd.DataFrame, hours: pd.DatetimeIndex, cutoff: pd.Timestamp) -> pd.Series:
    """Announced unavailable thermal MW per hourly product start, from notices known at `cutoff`.

    An outage counts for the hours it overlaps, weighted by the overlapped share of the hour.
    """
    cur = notices_as_of(notices, cutoff)
    out = np.zeros(len(hours))
    h0 = hours.values.astype("datetime64[ns]")
    h1 = h0 + np.timedelta64(1, "h")
    for s, e, mw in zip(cur["start_utc"].values, cur["end_utc"].values, cur["unavailable_mw"].values):
        lo = np.maximum(h0, s.astype("datetime64[ns]"))
        hi = np.minimum(h1, e.astype("datetime64[ns]"))
        share = np.clip((hi - lo) / np.timedelta64(1, "h"), 0, 1)
        out += mw * share
    return pd.Series(out, index=hours, name="notice_unavail_mw")


def returning_outage_hourly(notices: pd.DataFrame, hours: pd.DatetimeIndex, cutoff: pd.Timestamp) -> pd.Series:
    """MW of outages known at `cutoff` that are announced to end after `cutoff` but by the end of each hour.

    These units are counted as back in `thermal_announced_mw`, yet 78 % of notice revisions extend
    the end (mean +7.5 h), so this MW predicts the post-gate thermal shortfall (corr -0.49).
    """
    cur = notices_as_of(notices, cutoff)
    cur = cur[cur["end_utc"] > cutoff]
    out = np.zeros(len(hours))
    h1 = hours + pd.Timedelta(hours=1)
    for s, e, mw in zip(cur["start_utc"], cur["end_utc"], cur["unavailable_mw"]):
        out += mw * ((s <= hours) & (e <= h1))
    return pd.Series(out, index=hours, name="returning_outage_mw")


def commodity_daily(quotes: pd.DataFrame) -> pd.DataFrame:
    """Gas, coal, CO2 for each delivery day from the latest run strictly before that day's gate.

    Quotes carry a daily `trade_date` (UTC midnight). A run traded on D-1 00:00 is treated as known
    at the 12:00 D-1 gate.
    """
    q = quotes.copy()
    q["gate"] = q["delivery_date"] - pd.Timedelta(hours=12)
    q = q[q["trade_date"] <= q["gate"]]
    last = q.sort_values("trade_date").groupby(["delivery_date", "commodity"]).tail(1)
    return last.pivot(index="delivery_date", columns="commodity", values="price").add_suffix("_px")


def gate_frame(history_dir: str | Path) -> pd.DataFrame:
    """Hourly table: gate-known features plus outcomes (OUTCOME_COLS, ex post) for research.

    Gate-known: outlook (latest runs, installed, thermal_announced_mw), DA blend (`<tech>_da`),
    all three runs per provider, run revisions, commodity prices, calendar.
    """
    ph = load_category(history_dir, "prices_hourly").set_index("delivery_utc").sort_index()
    runs = forecast_runs_hourly(load_category(history_dir, "forecasts"))
    com = commodity_daily(load_category(history_dir, "commodity_quotes"))
    df = ph.join(da_blend(ph)).join(runs)
    for tech in TECHS:
        da_l9 = sum(w * df[f"{tech}_{p}_l9"] for w, p in zip(DA_WEIGHTS[tech], PROVIDERS))
        df[f"{tech}_rev"] = df[f"{tech}_da"] - da_l9  # last-run revision of the DA view
    day = df.index.floor("D")
    df = df.assign(**{c: com[c].reindex(day).values for c in com.columns})
    notices = load_category(history_dir, "thermal_notices")
    df["returning_outage_mw"] = pd.concat(
        returning_outage_hourly(notices, df.index[day == d], d - pd.Timedelta(hours=12)) for d in day.unique()
    ).reindex(df.index)
    df["hour"] = df.index.hour
    df["dow"] = df.index.dayofweek
    df["month"] = df.index.month
    return df


def gate_columns(df: pd.DataFrame) -> list[str]:
    """Columns of `gate_frame` that are known at the gate."""
    return [c for c in df.columns if c not in OUTCOME_COLS and c not in ("day", "delivery_day", "gate_utc")]


# ---------------------------------------------------------------------------------------------
# Structural spread model: spread_hat = sum_tech SPREAD_PER_MW[tech] * E[truth - DA view | gate].
# Walk-forward 2023-04..2024-12, sign x 180 MW, no impact: 35.4k EUR/day, t 8.6, 20/21 months > 0.
# ---------------------------------------------------------------------------------------------

TRUTH_COLS = {"solar": "solar_mw", "wind": "wind_mw", "load": "demand_mw"}


def run_columns(tech: str) -> list[str]:
    return [f"{tech}_{p}_l{lead}" for p in PROVIDERS for lead in RUN_LEADS_H]


def _design(X: pd.DataFrame, piece: str) -> np.ndarray:
    """Design matrix (with intercept) of one model piece; hour dummies for load and thermal."""
    hours = np.eye(24)[X["hour"].to_numpy(int)]
    if piece == "thermal":
        cols = [X[["returning_outage_mw"]].to_numpy(float), hours]
    elif piece == "load":
        cols = [X[run_columns("load")].to_numpy(float), hours]
    else:
        cols = [X[run_columns(piece)].to_numpy(float)]
    return np.column_stack([np.ones(len(X))] + cols)


def _ridge(A: np.ndarray, y: np.ndarray, lam: float = 1e-3) -> np.ndarray:
    return np.linalg.solve(A.T @ A + lam * np.eye(A.shape[1]), A.T @ y)


def fit_struct_model(frame: pd.DataFrame) -> dict[str, np.ndarray]:
    """Fit per-piece coefficients on rows with known outcomes (a `gate_frame` slice).

    solar/wind/load: target truth - DA view, from all 12 provider runs (+hour for load);
    thermal: target thermal_available - thermal_announced, from returning_outage_mw + hour.
    """
    f = frame.dropna(subset=["spread_eur_mwh"])
    model = {}
    for tech in TECHS:
        model[tech] = _ridge(_design(f, tech), (f[TRUTH_COLS[tech]] - f[f"{tech}_da"]).to_numpy(float))
    model["thermal"] = _ridge(_design(f, "thermal"), (f["thermal_available_mw"] - f["thermal_announced_mw"]).to_numpy(float))
    return model


def predict_spread(model: dict[str, np.ndarray], X: pd.DataFrame) -> pd.DataFrame:
    """Expected realised - DA (EUR/MWh) per row of gate inputs, plus each piece's contribution."""
    out = pd.DataFrame(index=X.index)
    for piece, coef in model.items():
        out[f"spread_{piece}"] = SPREAD_PER_MW[piece] * (_design(X, piece) @ coef)
    out["spread_hat"] = out.sum(axis=1)
    return out


def _frame(rows: list[dict] | pd.DataFrame, time_cols: tuple[str, ...]) -> pd.DataFrame:
    df = pd.DataFrame(rows).copy()
    for c in time_cols:
        df[c] = pd.to_datetime(df[c], utc=True)
    return df


def gate_inputs(products, forecast_rows, notice_rows) -> pd.DataFrame:
    """Live gate inputs for the struct model from feed rows known at the gate (12:00 UTC D-1).

    `products`: hourly product starts of one delivery day; `forecast_rows`: get_forecasts()["rows"]
    (all runs; runs not 17/9/1 h before the gate are ignored); `notice_rows`:
    get_outage_notices()["rows"]. A missing run falls back to the provider's next older/newer run,
    so the DA view (`<tech>_da`) uses the latest run like the brief's outlook.
    """
    hours = pd.DatetimeIndex(pd.to_datetime(list(products), utc=True))
    gate = hours.min().floor("D") - pd.Timedelta(hours=12)
    fc = _frame(forecast_rows, ("create_date_utc", "value_date_utc"))
    fc = fc[fc["create_date_utc"] <= gate]
    X = forecast_runs_hourly(fc).reindex(hours)
    for tech in TECHS:
        for p in PROVIDERS:
            cols = [f"{tech}_{p}_l{lead}" for lead in RUN_LEADS_H]  # oldest -> newest
            for c in cols:
                if c not in X:
                    X[c] = np.nan
            X[cols] = X[cols].ffill(axis=1).bfill(axis=1)
            X[f"{tech}_{p}"] = X[cols[-1]]
    X = X.join(da_blend(X))
    if len(notice_rows):
        nt = _frame(notice_rows, ("published_utc", "start_utc", "end_utc"))
        X["returning_outage_mw"] = returning_outage_hourly(nt, hours, gate).to_numpy()
    else:
        X["returning_outage_mw"] = 0.0
    X["hour"] = hours.hour
    return X
