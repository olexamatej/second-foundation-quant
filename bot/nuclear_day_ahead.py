"""Forecast hourly day-ahead prices using gate-known nuclear availability."""

from __future__ import annotations

import argparse
import json
from datetime import date
from functools import cache, lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from bot import _v1_core as v1, _v2_core as v2, strategy_v2
from bot.features import load_category, notice_unavailable_hourly, notices_as_of

HOUR = pd.Timedelta(hours=1)
OUTAGE = "announced_nuclear_unavailable_mw"
CHEAP_OFFERS = "cheap_thermal_offers"
# Freeze the capacity estimate at the first gate of the accepted price-forecast panel.
BLOCK_CALIBRATION_GATE = pd.Timestamp("2024-03-31T12:00:00Z")


def raw_residual(day: pd.DataFrame) -> pd.Series:
    blend = v2.with_da_view(day)
    return blend["load_da"] - blend["solar_da"] - blend["wind_da"]


def added_fossil_demand(net_load_mw, installed_mw, available_mw):
    with_outages = np.maximum(0, net_load_mw - available_mw)
    without_outages = np.maximum(0, net_load_mw - installed_mw)
    return (with_outages - without_outages) / 1000


def nuclear_unavailable(notices: pd.DataFrame, products: pd.DatetimeIndex, gate: pd.Timestamp) -> pd.Series:
    if notices.empty:
        return pd.Series(0.0, index=products, name=OUTAGE)
    # Choose the revision for the whole event before filtering by unit identity.
    known = notices_as_of(notices, gate)
    nuclear = known[known["unit_id"].str.fullmatch(r"NUC\d+", na=False)]
    return notice_unavailable_hourly(nuclear, products, gate).rename(OUTAGE)


@cache
def archive_notices() -> pd.DataFrame:
    return load_category(v2._archive(), "thermal_notices")


@cache
def nuclear_offer_inputs() -> tuple[pd.Series, pd.Series]:
    from bot._v1_backtest import load_curves

    archive = v2._archive()
    notices = archive_notices()
    history = v2.history_frame()
    unavailable = [
        nuclear_unavailable(notices, day.index, date - 12 * HOUR)
        for date, day in history.groupby(history.index.floor("D"))
    ]

    def supply_at(price, price_points, cumulative):
        index = np.searchsorted(price_points, price, side="right") - 1
        return cumulative[index] if index >= 0 else 0.0

    offers = {
        stamp: supply_at(20, prices, supply) - supply_at(0, prices, supply)
        for stamp, (prices, supply, _) in load_curves(archive).items()
    }
    return pd.concat(unavailable), pd.Series(offers, name=CHEAP_OFFERS)


@cache
def nuclear_training():
    outage, offers = nuclear_offer_inputs()
    timestamps = pd.to_datetime(v2.training_arrays()["t"], utc=True)
    residual = raw_residual(v2.history_frame().reindex(timestamps)).to_numpy()
    return residual, outage.reindex(timestamps).to_numpy(), offers.reindex(timestamps).to_numpy()


@lru_cache(maxsize=768)
def refit_day_ahead(cutoff: int, block_cutoff: int):
    data = v2.training_arrays()
    load, outage, offered = nuclear_training()
    blocks = (outage + offered)[data["t"] < block_cutoff]
    settled = blocks[np.isfinite(blocks)]
    if not len(settled):
        raise ValueError("No settled auction curves to estimate the nuclear block")
    block_size = float(np.median(settled))
    past = data["t"] < cutoff
    feature = added_fossil_demand(load[past], block_size, np.maximum(0, block_size - outage[past]))
    predictors = np.column_stack((data["F"][past], feature))
    model = v1.ridge_fit(predictors, data["d"][past], strategy_v2.LAM)
    return block_size, model


def forecast_features(day: pd.DataFrame) -> np.ndarray:
    columns = v2.training_arrays()["F_names"]
    return v1.features(day, v1.providers(day.columns))[columns].to_numpy()


def predict_from_day(day: pd.DataFrame, model, installed_mw: float, available_mw) -> np.ndarray:
    feature = added_fossil_demand(raw_residual(day).to_numpy(), installed_mw, available_mw)
    return v1.ridge_predict(model, np.column_stack((forecast_features(day), feature)))


def forecast(brief: dict, spreads: pd.DataFrame | None = None) -> pd.DataFrame:
    """Return baseline and nuclear price forecasts from the opening gate inputs."""
    products = pd.DatetimeIndex(pd.to_datetime(brief["products"], utc=True))
    if products.empty or not products.is_unique:
        raise ValueError("Expected unique hourly products in the opening brief")
    gate = strategy_v2._gate(brief)
    archived = products.isin(v2.history_frame().index).all()
    notice_rows = brief.get("_notices")
    if notice_rows is None and not archived:
        raise ValueError("A live brief must include its gate-time outage notices in _notices")
    if notice_rows is not None:
        notices = pd.DataFrame(notice_rows)
        if not notices.empty:
            for column in ("published_utc", "start_utc", "end_utc"):
                notices[column] = pd.to_datetime(notices[column], utc=True, format="mixed")
        outage = nuclear_unavailable(notices, products, gate)
    else:
        outage = nuclear_unavailable(archive_notices(), products, gate)
    if spreads is None:
        if not archived:
            raise ValueError("A live brief requires settled spreads before its gate")
        spreads = v1.history_spreads()
    spreads = spreads.copy()
    spreads["delivery_utc"] = pd.to_datetime(spreads["delivery_utc"], utc=True, format="mixed")
    spreads = spreads.loc[spreads["delivery_utc"].add(HOUR).le(gate)]
    if spreads.empty:
        raise ValueError("No spread observations had settled by this gate")

    day = strategy_v2.day_frame(brief, spreads)
    if day is None or not pd.DatetimeIndex(day["delivery_utc"]).equals(products):
        raise ValueError("The opening brief has incomplete hourly outlooks")
    cutoff = min((gate - HOUR).value + 1, int(v2.training_arrays()["t"].max()) + 1)
    block_cutoff = (min(gate, BLOCK_CALIBRATION_GATE) - HOUR).value + 1
    installed, fitted = refit_day_ahead(cutoff, block_cutoff)
    available = np.maximum(0, installed - outage.to_numpy())
    baseline = v1.ridge_predict(v2.fitted(cutoff, False, strategy_v2.LAM)["da"], forecast_features(day))
    predicted = predict_from_day(day, fitted, installed, available)
    if not np.isfinite(baseline).all() or not np.isfinite(predicted).all():
        raise ValueError("The opening brief produced non-finite day-ahead forecasts")
    return pd.DataFrame({
        "delivery_utc": products,
        "baseline_da_eur_mwh": baseline,
        "nuclear_da_eur_mwh": predicted,
        "announced_nuclear_available_mw": available,
    })


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--archive-day", type=date.fromisoformat, metavar="YYYY-MM-DD")
    source.add_argument("--brief", type=Path, help="Opening brief JSON including _notices for live delivery")
    parser.add_argument("--spreads", type=Path, help="CSV of prior delivery_utc and spread, required for live delivery")
    args = parser.parse_args()
    try:
        if args.archive_day is not None:
            products = pd.date_range(str(args.archive_day), periods=24, freq="h", tz="UTC")
            brief = {"products": [product.isoformat() for product in products]}
        else:
            brief = json.loads(args.brief.read_text())
        spreads = pd.read_csv(args.spreads) if args.spreads else None
        print(forecast(brief, spreads).to_csv(index=False), end="")
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(2, f"Forecast unavailable: {error}\n")


if __name__ == "__main__":
    main()
