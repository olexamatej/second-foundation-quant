"""Forecast one original-style gate offline, or verify parity on an archived gate."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import date
import gzip
import json
import math
from numbers import Real
from pathlib import Path
import time

import numpy as np
import pandas as pd

from research.grid_model import panel
from research.grid_model.curve_features import attach_curve_forecasts
from sf_harness.strategies.grid_fit import TARGET_HATS
from sf_harness.strategies.grid_portfolio import forecast_gate

try:
    from sf_hackathon_client import Order
except ModuleNotFoundError as error:
    if error.name != "sf_hackathon_client":
        raise
    Order = None


_DAY = pd.Timedelta(days=1)
_CURVE_LAGS = (2, 7)
_RTOL = 1e-10
_ATOL = 1e-7
_QUOTE_COLUMNS = ("commodity", "trade_date", "delivery_date", "price")
_NOTICE_COLUMNS = (
    "event_id", "unit_id", "version", "published_utc", "start_utc", "end_utc", "unavailable_mw"
)
_LIMIT_COLUMNS = {
    "buy_cap": "max_buy_mw_per_product",
    "sell_cap": "max_sell_mw_per_product",
    "price_floor": "price_floor_eur_mwh",
    "price_cap": "price_cap_eur_mwh",
}


def _read_json(path: Path) -> dict:
    if path.suffix == ".gz":
        with gzip.open(path, "rt", encoding="utf-8") as source:
            return json.load(source)
    return json.loads(path.read_text(encoding="utf-8"))


def _load_brief(args: argparse.Namespace, frozen: dict) -> dict:
    if args.brief is not None:
        payload = _read_json(args.brief)
        return payload.get("brief", payload)

    day = pd.Timestamp(args.replay_day, tz="UTC")
    first = pd.Timestamp(frozen["provenance"]["selection_stop_utc_exclusive"])
    stop = pd.Timestamp(frozen["provenance"]["stop_utc_exclusive"])
    if not first <= day < stop:
        raise ValueError("Replay requires a delivery day in the frozen confirmation window.")
    archive = _read_json(args.official / f"{day.date()}.json.gz")
    if archive["game"] != panel.GAME or archive["revision"] != 0:
        raise ValueError("The archived gate differs from the pinned original market.")
    brief = archive["brief"]
    if brief["delivery_day"] != day.date().isoformat():
        raise ValueError("The archived brief is for a different delivery day.")
    return brief


def _gate_frame(brief: dict) -> pd.DataFrame:
    day = pd.Timestamp(brief["delivery_day"], tz="UTC")
    products = panel._products(day)
    brief_products = pd.DatetimeIndex(pd.to_datetime(brief["products"], utc=True))
    if brief.get("voided_by") or not brief_products.equals(products):
        raise ValueError("Expected a valid brief with 24 ordered UTC delivery products.")
    gate = pd.Timestamp(brief["simulated_gate_at"])
    if pd.isna(gate) or gate.tz is None or gate >= day:
        raise ValueError("The simulated gate must be a timezone-aware time before delivery.")

    outlook = panel._product_rows(brief["outlook"], "delivery_utc", products)
    opening = pd.DataFrame(outlook, index=products).reindex(columns=panel.OUTLOOK_COLUMNS)
    opening = opening.apply(pd.to_numeric)
    opening["gate_utc"] = gate.tz_convert("UTC")
    for column, key in _LIMIT_COLUMNS.items():
        opening[column] = float(brief["order_constraints"][key])
    return opening


def _snapshot(args: argparse.Namespace, day: pd.Timestamp, label: str) -> dict:
    explicit_path = getattr(args, label)
    if explicit_path is not None:
        return _read_json(explicit_path)
    if args.replay_day is None:
        path = args.feeds / f"{day.date()}-{label}.json.gz"
        if path.is_file():
            return panel._feed(args.feeds, day, label)
    start = pd.Timestamp(panel.START, tz="UTC")
    chunk_start = day - ((day - start).days % 3) * _DAY
    return panel._feed(args.feeds, chunk_start, label)


def _add_opening_feeds(
    opening: pd.DataFrame, history: pd.DataFrame, args: argparse.Namespace
) -> pd.DataFrame:
    day = opening.index[0]
    gate = opening["gate_utc"].iat[0]
    quotes = panel._dated_rows(
        _snapshot(args, day, "quotes"), _QUOTE_COLUMNS, ("trade_date", "delivery_date")
    )
    notices = panel._dated_rows(
        _snapshot(args, day, "notices"), _NOTICE_COLUMNS, ("published_utc", "start_utc", "end_utc")
    )
    for column in ("version", "unavailable_mw"):
        notices[column] = pd.to_numeric(notices[column])
    for commodity, price in panel._latest_quotes(quotes, day, gate).items():
        opening[commodity] = price
    opening = opening.join(panel._notice_mw(notices, day, gate))

    # Keep an hourly grid for the helper's positional lags. Only these two
    # matured days have outlook and curve data in the scratch frame.
    first = day - max(_CURVE_LAGS) * _DAY
    grid = pd.date_range(first, periods=24 * (max(_CURVE_LAGS) + 1), freq="h")
    columns = [*panel.OUTLOOK_COLUMNS, "price_cap"]
    sources = [opening[columns]]
    curves = [(None, None, None)] * len(grid)
    for lag in _CURVE_LAGS:
        source_day = day - lag * _DAY
        if source_day + _DAY > gate:
            raise ValueError(f"The D−{lag} auction has not matured by the opening gate.")
        sources.append(history.loc[panel._products(source_day), columns])
        offset = grid.get_loc(source_day)
        curves[offset : offset + 24] = panel.curves_for_day(args.feeds, source_day)
    scratch = pd.concat(sources).reindex(grid)
    repriced = attach_curve_forecasts(scratch, curves)
    for lag in _CURVE_LAGS:
        column = f"merit_shift_{lag}d"
        opening[column] = repriced.loc[opening.index, column]
    return opening


def _validate_orders(orders: list[dict], brief: dict, products: pd.DatetimeIndex) -> list[dict]:
    limits = brief["order_constraints"]
    volumes = defaultdict(float)
    counts = Counter()
    output = []
    for order in orders:
        if set(order) != {"delivery_utc", "side", "price_eur_mwh", "volume_mw"}:
            raise ValueError("Order fields differ from the organizer schema.")
        delivery = pd.Timestamp(order["delivery_utc"])
        side, price, volume = (order[key] for key in ("side", "price_eur_mwh", "volume_mw"))
        if delivery.tz is None or delivery not in products or side not in {"buy", "sell"}:
            raise ValueError("Order has an invalid product or side.")
        if any(isinstance(v, bool) or not isinstance(v, Real) or not math.isfinite(v) for v in (price, volume)):
            raise ValueError("Order price and volume must be finite numbers.")
        if volume <= 0 or not limits["price_floor_eur_mwh"] <= price <= limits["price_cap_eur_mwh"]:
            raise ValueError("Order price or volume violates the opening limits.")

        key = (delivery, side)
        volumes[key] += volume
        counts[key] += 1
        count_limit = limits.get("max_orders_per_side_per_product", 1)
        capacity = limits[f"max_{side}_mw_per_product"]
        if volumes[key] > capacity + 1e-9 or counts[key] > count_limit:
            raise ValueError(f"Orders exceed the opening {side} limits at {delivery}.")
        if Order is None:
            output.append(order)
        else:
            output.append(Order(delivery.to_pydatetime(), side, price, volume).to_json())
    return output


def _attribution_error(predictions: pd.DataFrame, attribution: dict) -> float:
    max_error = 0.0
    for target, hat in TARGET_HATS.items():
        parts = attribution[target].loc[predictions.index]
        total = parts.drop(columns="prediction").sum(axis=1, skipna=False)
        np.testing.assert_allclose(
            total, predictions[hat], rtol=_RTOL, atol=_ATOL, err_msg=f"Attribution for {target}"
        )
        max_error = max(max_error, float((total - predictions[hat]).abs().max()))
    return max_error


def _parity(path: Path, predictions: pd.DataFrame) -> float:
    reference = pd.read_parquet(path, columns=list(TARGET_HATS.values()))
    expected = reference.loc[predictions.index, predictions.columns].to_numpy(dtype=float)
    actual = predictions.to_numpy(dtype=float)
    np.testing.assert_allclose(actual, expected, rtol=_RTOL, atol=_ATOL, err_msg="Gate predictions")
    return float(np.abs(actual - expected).max())


def _records(frame: pd.DataFrame) -> list[dict]:
    return frame.assign(delivery_utc=frame.index.strftime("%Y-%m-%dT%H:%M:%SZ")).to_dict("records")


def _run(args: argparse.Namespace) -> tuple[dict, dict]:
    start = time.perf_counter()
    frozen = _read_json(args.frozen)
    brief = _load_brief(args, frozen)
    opening = _gate_frame(brief)

    # Every delivery hour retained here belongs to a day that ended at or
    # before the gate. A current-day target is unnecessary even for replay.
    cutoff = opening["gate_utc"].iat[0].normalize().to_pydatetime()
    history = pd.read_parquet(args.panel, filters=[("delivery_utc", "<", cutoff)])
    history = history.drop(columns=list(TARGET_HATS.values()), errors="ignore")
    opening = _add_opening_feeds(opening, history, args)
    orders, predictions, attribution = forecast_gate(history, opening, frozen["groups"])
    orders = _validate_orders(orders, brief, opening.index)
    elapsed = time.perf_counter() - start

    summary = {
        "delivery_day": brief["delivery_day"],
        "gate_prediction_seconds": round(elapsed, 6),
        "order_count": len(orders),
        "order_validator": "organizer_kit_and_limits" if Order is not None else "schema_and_limits",
        "max_attribution_error": _attribution_error(predictions, attribution),
    }
    if args.replay_day is not None:
        summary["max_gate_parity_error"] = _parity(args.predictions, predictions)

    output = {
        **summary,
        "orders": orders,
        "forecasts": _records(predictions),
        "attribution": {target: _records(parts) for target, parts in attribution.items()},
    }
    return summary, output


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frozen", type=Path, required=True)
    parser.add_argument("--panel", type=Path, help="Matured hourly panel. Defaults beside frozen.json.")
    parser.add_argument("--feeds", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--brief", type=Path, help="Original-style opening brief in JSON or JSON.gz.")
    mode.add_argument("--replay-day", type=date.fromisoformat, help="Archived UTC day (YYYY-MM-DD).")
    parser.add_argument("--official", type=Path, help="Official opening archive for replay.")
    parser.add_argument("--predictions", type=Path, help="Reference predictions parquet for replay.")
    parser.add_argument("--quotes", type=Path, help="Optional dated commodity quote snapshot.")
    parser.add_argument("--notices", type=Path, help="Optional dated outage notice snapshot.")
    parser.add_argument("--output", type=Path, help="Write detailed JSON here and print a summary.")
    args = parser.parse_args()
    if args.replay_day is not None and args.official is None:
        parser.error("--replay-day requires --official")
    args.panel = args.panel or args.frozen.with_name("panel.parquet")
    args.predictions = args.predictions or args.frozen.with_name("panel_predictions.parquet")

    summary, output = _run(args)
    if args.output is None:
        print(json.dumps(output, allow_nan=False))
    else:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(output, allow_nan=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(summary, allow_nan=False))


if __name__ == "__main__":
    main()
