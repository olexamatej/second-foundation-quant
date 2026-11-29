"""Rebuild a gate's pinned forecasts and emit an offline order book."""

from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import date
import gzip
from io import BytesIO
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory
import time
from unittest.mock import patch

import numpy as np
import pandas as pd

from research.grid_model import panel, predict, transfer
from research.grid_model.extension_eval import hybrid_gate
from research.grid_model.study import _digest, _write_json
from sf_harness.strategies.grid_fit import TARGET_HATS
from sf_harness.strategies.grid_portfolio import forecast_gate


_DAY = pd.Timedelta(days=1)
_PRICE_COLUMNS = ["da", "settlement"]
_PRODUCER_COLUMNS = [*transfer._STRUCTURAL_OUTPUTS.values(), "da", "spread_hat", "ladder_cap_mw", "settlement"]
_FIXED_SLOTS = ("thermal_available_mw", "demand_mw")
_BRIEF_KEY = re.compile(r'"brief"\s*:\s*(?=\{)')
_OPENING_FIELDS = (
    "delivery_day", "simulated_gate_at", "products", "outlook", "order_constraints", "market_timezone",
    "game_id", "history_revision", "round_id", "id", "voided_by",
)


def _opening_only(path: Path, *, standalone: bool = False) -> dict:
    """Decode only the archive header and brief, before the market and receipt fields."""
    opener = gzip.open if path.suffix == ".gz" else open
    decoder = json.JSONDecoder()
    header = None
    content = ""
    with opener(path, "rt", encoding="utf-8") as source:
        while chunk := source.read(4096):
            content += chunk
            if header is None:
                key = _BRIEF_KEY.search(content)
                if key is None:
                    continue
                prefix = content[:key.start()].rstrip().removesuffix(",")
                header = decoder.decode(prefix + "}")
                if set(header) - {"game", "revision", "team", "release"}:
                    raise ValueError(f"Unexpected fields before the archived opening in {path}.")
                content = content[key.end():]
            try:
                brief, _ = decoder.raw_decode(content)
            except json.JSONDecodeError:
                continue
            if not standalone and (header.get("game") != panel.GAME or header.get("revision") != 0):
                raise ValueError(f"Unexpected archived opening identity in {path}.")
            return _clean_brief(brief, path)
    if standalone and header is None:
        return _clean_brief(decoder.decode(content), path)
    raise ValueError(f"Missing complete opening brief in {path}.")


def _clean_brief(brief: dict, path: Path) -> dict:
    if brief.get("game_id", panel.GAME) != panel.GAME or brief.get("history_revision", 0) != 0:
        raise ValueError(f"Unexpected original Round 2 identity in {path}.")
    clean = {key: brief[key] for key in _OPENING_FIELDS if key in brief}
    limits = clean["order_constraints"]
    if limits.get("max_orders_per_side_per_product") is None:
        clean["order_constraints"] = {**limits, "max_orders_per_side_per_product": 1}
    return clean


def _archived_brief(official: Path, day: pd.Timestamp) -> dict:
    path = official / f"{day.date()}.json.gz"
    brief = _opening_only(path)
    if brief["delivery_day"] != str(day.date()):
        raise ValueError(f"Archived opening date differs from {path.name}.")
    return brief


def _market_tape(args: argparse.Namespace, opening: pd.DataFrame, previous: pd.DataFrame) -> pd.DataFrame:
    day, gate = opening.index[0], opening.gate_utc.iat[0]
    # Pinned production features consume the already released hours from D−1.
    # Project only those price fields, and never select rows from delivery day D.
    prior = pd.read_parquet(
        args.panel, columns=[*_PRICE_COLUMNS, "gate_utc"],
        filters=[("delivery_utc", "<", day.to_pydatetime()),
                 ("delivery_utc", "<=", (gate - panel.HOUR).to_pydatetime())],
    )
    dates = pd.date_range(
        pd.Timestamp(panel.START, tz="UTC"), day + pd.Timedelta(hours=23),
        freq="h", name="delivery_utc", unit=opening.index.unit,
    )
    tape = prior.reindex(dates)
    if args.recent_prices is not None:
        latest = pd.read_parquet(
            args.recent_prices, columns=[*_PRICE_COLUMNS, "published_utc"],
            filters=[("delivery_utc", ">=", previous.index[0].to_pydatetime()),
                     ("delivery_utc", "<", day.to_pydatetime()),
                     ("delivery_utc", "<=", (gate - panel.HOUR).to_pydatetime()),
                     ("published_utc", "<=", gate.to_pydatetime())],
        )
        if not latest.index.is_unique:
            raise ValueError("Recent price input must have one released observation per UTC hour.")
        tape.loc[latest.index, _PRICE_COLUMNS] = latest[_PRICE_COLUMNS]
    if previous.gate_utc.iat[0] >= gate:
        raise ValueError("The previous day's opening was issued after this gate.")
    previous_gate = tape.loc[previous.index, "gate_utc"].dropna()
    if not previous_gate.eq(previous.gate_utc.iat[0]).all():
        raise ValueError("Previously recorded gate differs from the previous opening.")
    tape.loc[previous.index, "gate_utc"] = previous.gate_utc
    tape.loc[opening.index, "gate_utc"] = opening.gate_utc
    if tape.gate_utc.isna().any():
        raise ValueError("Pinned cold rebuild requires an uninterrupted opening history from 2025-07-31.")
    return tape


def _payload(path: Path) -> dict:
    data = predict._read_json(path)
    if str(data["game_id"]) != panel.GAME or data.get("history_revision", 0) != 0:
        raise ValueError(f"Unexpected feed identity in {path}.")
    return data


def _forecast_override(source: Path, feeds: Path, delivery_day: str) -> None:
    path = feeds / f"{delivery_day}-forecasts.json.gz"
    path.unlink(missing_ok=True)
    with gzip.open(path, "wt", encoding="utf-8") as destination:
        json.dump(_payload(source), destination, allow_nan=False)


def _produce(job_path: Path) -> None:
    job = predict._read_json(job_path)
    scratch = job_path.parent
    tape = pd.read_parquet(scratch / "market.parquet")
    official = Path(job["official"])
    feeds = Path(job["feeds"])
    day = tape.index[-1].normalize()
    overrides = {str(day.date()): job["brief"], str((day - _DAY).date()): job["previous_brief"]}

    def read(path):
        if path.parent != official:
            return panel._read(path)
        key = path.name.removesuffix(".json.gz")
        brief = overrides.get(key)
        if brief is None:
            brief = _archived_brief(official, pd.Timestamp(key, tz="UTC"))
        return {"game": panel.GAME, "revision": 0, "brief": brief}

    notes_override = job.get("notices")
    archived_notices = transfer._notice_source(feeds)

    def notices(delivery, gate):
        if delivery != day or notes_override is None:
            return archived_notices(delivery, gate)
        return [row for row in _payload(Path(notes_override))["rows"] if pd.Timestamp(row["published_utc"]) <= gate]

    extra_components = None
    if job.get("include_structural"):
        from research.grid_model.upgrade_execution import structural_tape

        extra_components = structural_tape
    with patch.object(transfer, "_read", read), patch.object(transfer, "_notice_source", lambda _: notices):
        production, _, provenance = transfer._production_forecasts(
            tape, official, feeds, Path(job["archive"]), Path(job["pinned_repo"]), extra_components=extra_components,
        )
    if not production.index.equals(tape.index) or not np.isfinite(production["settlement"]).all():
        raise ValueError("Pinned replay did not produce a complete absolute settlement forecast tape.")
    production.to_parquet(scratch / "production.parquet")
    _write_json(scratch / "production.json", provenance)


def _cold_production(args, tape, brief, previous_brief, *, include_structural=False) -> tuple[pd.DataFrame, dict]:
    with TemporaryDirectory(prefix="sf-hybrid-") as dirname:
        scratch = Path(dirname)
        snapshot = scratch / "source"
        snapshot.mkdir()
        pinned = subprocess.check_output(
            ["git", "-C", str(args.pinned_repo), "archive", "--format=tar", "--prefix=bot/",
             f"{transfer.PINNED_ORIGIN}:bot"],
        )
        with tarfile.open(fileobj=BytesIO(pinned), mode="r:") as tar:
            tar.extractall(snapshot, filter="data")

        feeds = scratch / "feeds"
        feeds.mkdir()
        for pattern in ("*-forecasts.json.gz", "*-notices.json.gz"):
            for path in args.feeds.glob(pattern):
                (feeds / path.name).symlink_to(path.resolve())
        if args.forecasts is not None:
            _forecast_override(args.forecasts, feeds, brief["delivery_day"])

        tape.to_parquet(scratch / "market.parquet")
        job = scratch / "job.json"
        _write_json(job, {
            "official": str(args.official.resolve()), "feeds": str(feeds), "archive": str(args.archive.resolve()),
            "pinned_repo": str(args.pinned_repo.resolve()), "brief": brief, "previous_brief": previous_brief,
            "notices": str(args.notices.resolve()) if args.notices else None,
            "include_structural": include_structural,
        })
        project = Path(__file__).resolve().parents[2]
        env = {key: value for key, value in os.environ.items() if not key.startswith("SF_")}
        paths = [str(snapshot), str(project)]
        if env.get("PYTHONPATH"):
            paths.append(env["PYTHONPATH"])
        env["PYTHONPATH"] = os.pathsep.join(paths)
        env["OPENBLAS_NUM_THREADS"] = "1"
        subprocess.run(
            [sys.executable, "-P", "-m", "research.grid_model.hybrid_predict", "--_produce", str(job)],
            env=env, stdout=sys.stderr, check=True,
        )
        return pd.read_parquet(scratch / "production.parquet"), predict._read_json(scratch / "production.json")


def _replay_parity(reference_path: Path, producer: pd.DataFrame, products: pd.DatetimeIndex) -> dict:
    reference = pd.read_parquet(
        reference_path, columns=_PRODUCER_COLUMNS,
        filters=[("delivery_utc", ">=", products[0].to_pydatetime()),
                 ("delivery_utc", "<=", products[-1].to_pydatetime())],
    )
    current = producer.loc[products, _PRODUCER_COLUMNS]
    pd.testing.assert_index_equal(reference.index.as_unit("ns"), current.index.as_unit("ns"), check_names=False)
    np.testing.assert_allclose(current, reference, rtol=1e-10, atol=1e-7, err_msg="Pinned production gate forecast")
    return {"reference_sha256": _digest(reference_path),
            "max_absolute_difference": float(np.abs(current.to_numpy() - reference.to_numpy()).max())}


def _spread_attribution(forecasts: pd.DataFrame, production: pd.DataFrame) -> tuple[pd.DataFrame, float]:
    producer = production.loc[forecasts.index]
    production_da = producer["da"]
    production_spread = producer["spread_hat"]
    production_settlement = production_da + production_spread
    clean_da = forecasts["da_hat"]
    expected_spread = forecasts["settlement_hat"] - clean_da
    da_difference = production_da - clean_da
    reconstructed = production_spread + da_difference
    np.testing.assert_allclose(production_settlement, forecasts["settlement_hat"], rtol=1e-10, atol=1e-7)
    np.testing.assert_allclose(reconstructed, expected_spread, rtol=1e-10, atol=1e-7)
    parts = pd.DataFrame({
        "clean_da_eur_mwh": clean_da,
        "production_da_eur_mwh": production_da,
        "production_settlement_eur_mwh": production_settlement,
        "production_spread_eur_mwh": production_spread,
        "production_da_minus_clean_da_eur_mwh": da_difference,
        "expected_trading_spread_eur_mwh": expected_spread,
    })
    return parts, float((reconstructed - expected_spread).abs().max())


def _fixed_choices(path: Path) -> dict[str, bool]:
    payload = predict._read_json(path)
    slots = payload.get("slots")
    if payload.get("pinned") != transfer.PINNED_ORIGIN or not isinstance(slots, dict):
        raise ValueError("Fixed ladder choices must identify the pinned production commit and qualified slots.")
    if set(slots) != set(_FIXED_SLOTS) or any(type(enabled) is not bool for enabled in slots.values()):
        raise ValueError("Fixed ladder choices require boolean thermal_available_mw and demand_mw slots.")
    return slots


def _fixed_physical(args: argparse.Namespace, history: pd.DataFrame, opening: pd.DataFrame,
                    producer: pd.DataFrame, slots: dict[str, bool]) -> dict[str, pd.Series | None]:
    from research.grid_model import upgrade_demand, upgrade_thermal

    thermal, demand = None, None
    if slots["thermal_available_mw"]:
        thermal_frame = pd.concat([history, opening])
        thermal_frame["production_thermal_mw"] = producer["thermal_available_mw"]
        values = upgrade_thermal.forecast(thermal_frame)
        thermal = pd.Series(values, index=thermal_frame.index).loc[opening.index]
    if slots["demand_mw"]:
        if not set(upgrade_demand.REVISION_COLUMNS).issubset(history.columns):
            history = upgrade_demand.add_inputs(history, args.feeds)
        if args.forecasts is None:
            demand_opening = upgrade_demand.add_inputs(opening, args.feeds)
        else:
            with TemporaryDirectory(prefix="sf-hybrid-demand-") as dirname:
                feeds = Path(dirname)
                _forecast_override(args.forecasts, feeds, str(opening.index[0].date()))
                demand_opening = upgrade_demand.add_inputs(opening, feeds)
        demand_frame = pd.concat([history, demand_opening])
        values = upgrade_demand.forecast(demand_frame)
        demand = pd.Series(values, index=demand_frame.index).loc[opening.index]
    return {"thermal_mw": thermal, "demand_mw": demand}


def _fixed_parity(path: Path, orders: list[dict], signals: pd.DataFrame) -> dict:
    from research.grid_model.recenter import _signature

    reference = predict._read_json(path)
    expected = pd.DataFrame(reference["signals"])
    expected.index = pd.DatetimeIndex(pd.to_datetime(expected.pop("delivery_utc"), utc=True))
    expected.index = expected.index.as_unit(signals.index.unit)
    pd.testing.assert_index_equal(expected.index, signals.index, check_names=False)
    expected = expected.loc[:, signals.columns].to_numpy(dtype=float)
    actual = signals.to_numpy(dtype=float)
    np.testing.assert_allclose(actual, expected, rtol=1e-10, atol=1e-7, err_msg="Fixed ladder signals")
    if _signature(reference["orders"]) != _signature(orders):
        raise ValueError("Fixed ladder orders differ from the batch reference.")
    return {
        "reference_sha256": _digest(path),
        "orders_match": True,
        "max_signal_absolute_difference": float(np.abs(actual - expected).max()),
    }


def _run(args: argparse.Namespace) -> tuple[dict, dict]:
    started = time.perf_counter()
    frozen = predict._read_json(args.frozen)
    choices_path = getattr(args, "fixed_ladder_choices", None)
    slots = _fixed_choices(choices_path) if choices_path is not None else None
    if args.replay_day is None:
        brief = _opening_only(args.brief, standalone=True)
    else:
        day = pd.Timestamp(args.replay_day, tz="UTC")
        if day < pd.Timestamp(frozen["provenance"]["selection_stop_utc_exclusive"]):
            raise ValueError("Replay requires a delivery day on or after frozen confirmation begins.")
        brief = _archived_brief(args.official, day)
    opening = predict._gate_frame(brief)
    day, gate = opening.index[0], opening.gate_utc.iat[0]
    previous_brief = (_opening_only(args.previous_brief, standalone=True) if args.previous_brief else
                      _archived_brief(args.official, day - _DAY))
    previous = predict._gate_frame(previous_brief)
    if previous.index[0] != day - _DAY:
        raise ValueError("The previous opening must contain D−1 products.")
    history = pd.read_parquet(args.panel, filters=[("delivery_utc", "<", gate.normalize().to_pydatetime())])
    history = history.drop(columns=list(TARGET_HATS.values()), errors="ignore")
    for path in (args.quotes, args.notices):
        if path is not None:
            _payload(path)
    opening = predict._add_opening_feeds(opening, history, args)
    tape = _market_tape(args, opening, previous)
    rebuilt_at = time.perf_counter()
    producer, provenance = _cold_production(args, tape, brief, previous_brief, include_structural=slots is not None)
    production_seconds = time.perf_counter() - rebuilt_at
    mode_info, physical_records = {}, {}
    if slots is None:
        orders, forecasts, attribution = hybrid_gate(
            history, opening, frozen["groups"], producer["settlement"],
            max_orders_per_side_per_product=brief["order_constraints"].get("max_orders_per_side_per_product", 1),
        )
        spread_parts, spread_error = _spread_attribution(forecasts, producer)
        attribution["settlement"] = attribution["settlement"].rename(
            columns={"external_correction": "pinned_settlement_minus_clean_settlement"},
        )
    else:
        from research.grid_model.upgrade_execution import gate_signals, orders_for_gate

        _, forecasts, attribution = forecast_gate(history, opening, frozen["groups"])
        physical = _fixed_physical(args, history, opening, producer, slots)
        spread_parts = gate_signals(opening.index, forecasts["da_hat"], producer, **physical)
        orders = orders_for_gate(brief, forecasts["da_hat"], producer, **physical)
        spread_error = float((spread_parts["implied_settlement"] - spread_parts["auction_center"]
                              - spread_parts["trading_spread"]).abs().max())
        mode_info = {"forecast_mode": "fixed_ladder", "fixed_ladder_slots": slots,
                     "fixed_ladder_choices_sha256": _digest(choices_path)}
        physical_forecasts = pd.DataFrame(index=opening.index)
        for slot, replacement in zip(_FIXED_SLOTS, physical.values(), strict=True):
            pinned = producer.loc[opening.index, slot]
            physical_forecasts[f"pinned_{slot}"] = pinned
            physical_forecasts[f"used_{slot}"] = pinned if replacement is None else replacement
        physical_records = {"fixed_ladder_physical_forecasts": predict._records(physical_forecasts)}
    orders = predict._validate_orders(orders, brief, opening.index)
    by_product = defaultdict(list)
    for order in orders:
        by_product[pd.Timestamp(order["delivery_utc"])].append(order)
    summary = {
        **mode_info,
        "delivery_day": brief["delivery_day"], "simulated_gate_utc": gate.isoformat(),
        "frozen_config_sha256": _digest(args.frozen), "production_origin": transfer.PINNED_ORIGIN,
        "production_rebuild_seconds": round(production_seconds, 6),
        "gate_prediction_seconds": round(time.perf_counter() - started, 6),
        "production_rebuild_days": len(tape) // 24,
        "released_previous_day_price_hours": int(tape.loc[previous.index, _PRICE_COLUMNS].notna().all(axis=1).sum()),
        "order_count": len(orders),
        "order_validator": "organizer_kit_and_limits" if predict.Order is not None else "schema_and_limits",
        "max_attribution_error": predict._attribution_error(forecasts, attribution),
        "max_trading_spread_reconstruction_error_eur_mwh": spread_error,
    }
    if args.production_forecasts is not None and (args.replay_day is not None or slots is not None):
        summary["production_parity"] = _replay_parity(args.production_forecasts, producer, opening.index)
    reference = getattr(args, "fixed_ladder_reference", None)
    if reference is not None:
        summary["fixed_ladder_parity"] = _fixed_parity(reference, orders, spread_parts)
    return summary, {
        **summary,
        **physical_records,
        "orders": orders,
        "products": [{"delivery_utc": product.isoformat(), "orders": by_product[product]} for product in opening.index],
        "forecasts": predict._records(forecasts),
        "attribution": {target: predict._records(parts) for target, parts in attribution.items()},
        "trading_spread_attribution": predict._records(spread_parts),
        "production_forecast": predict._records(producer.loc[opening.index]),
        "production_provenance": provenance,
    }


def main() -> None:
    if len(sys.argv) == 3 and sys.argv[1] == "--_produce":
        _produce(Path(sys.argv[2]))
        return
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--brief", type=Path, help="Original-style opening brief as JSON or JSON.gz")
    mode.add_argument("--replay-day", type=date.fromisoformat, help="Original or extension delivery date")
    for option in ("frozen", "official", "feeds", "archive", "pinned-repo"):
        parser.add_argument(f"--{option}", type=Path, required=True)
    parser.add_argument("--panel", type=Path, help="Historical hourly panel, defaults beside frozen.json")
    parser.add_argument("--forecasts", type=Path, help="Optional opening-date detailed provider snapshot")
    parser.add_argument("--quotes", type=Path, help="Optional opening-date fuel quote snapshot")
    parser.add_argument("--notices", type=Path, help="Optional outage snapshot covering D−1 and D")
    parser.add_argument("--previous-brief", type=Path, help="D−1 opening if it is absent from the archive")
    parser.add_argument("--recent-prices", type=Path, help="D−1 hourly prices parquet with published_utc")
    parser.add_argument("--production-forecasts", type=Path, help="Independent production forecast parquet for replay")
    parser.add_argument("--fixed-ladder-choices", type=Path, help="Qualified physical slots for the pinned fixed ladder")
    parser.add_argument("--fixed-ladder-reference", type=Path, help="Independent batch gate JSON with orders and signals")
    parser.add_argument("--output", type=Path, help="Write the full offline book here and print a summary")
    args = parser.parse_args()
    if args.fixed_ladder_reference is not None and args.fixed_ladder_choices is None:
        parser.error("--fixed-ladder-reference requires --fixed-ladder-choices")
    args.panel = args.panel or args.frozen.with_name("panel.parquet")
    if args.fixed_ladder_choices is None:
        args.production_forecasts = args.production_forecasts or args.frozen.with_name("production_forecasts.parquet")
    summary, output = _run(args)
    if args.output is None:
        print(json.dumps(output, allow_nan=False))
    else:
        _write_json(args.output, output)
        print(json.dumps(summary, allow_nan=False))


if __name__ == "__main__":
    main()
