"""Compare a pinned active production forecast in a single frozen model slot."""

import argparse
from contextlib import ExitStack
from dataclasses import dataclass
from functools import lru_cache
import gzip
from hashlib import sha256
from importlib import import_module
from importlib.util import find_spec
import json
import os
from pathlib import Path
import subprocess
from unittest.mock import patch

import numpy as np
import pandas as pd

from research.grid_model.component_evals import _ComponentProblem, _cutoff, _evidence, _validate_hours
from research.grid_model.panel import GAME, HOUR, START, STOP, _read
from research.grid_model.study import _digest, _manifest_digest, _write_json
from research.grid_model.trading import evaluate_trade_variant
from sf_harness.evaluator import run_evaluation
from sf_harness.strategies.grid_fit import TARGET_HATS, counterfactual_component


PINNED_ORIGIN = "e8c7c4e61f0017a078771e08acc1069e11e25410"
_ARCHIVE = "bf318d540b5eada3e4afe38afe0c48655caa0b6ba33acfc8f43970ff12353c3f"
_PRODUCTION_FORECAST = "production_forecast"
_STRUCTURAL_OUTPUTS = {"load": "demand_mw", "solar": "solar_mw", "wind": "wind_mw"}
_UNAVAILABLE = {
    "nuclear_offer_mw": "The active nuclear returning-outage overlay adjusts spread in EUR/MWh. It has no nuclear offer-MW output.",
    "other_thermal_mw": "The active imbalance ridge forecasts total thermal availability. There is no separate non-nuclear capacity forecast.",
    "fossil_cleared_mw": "The active forecasting chain produces prices, without a gross fossil-eligible ask volume forecast.",
    "flex_cleared_mw": "The active forecasting chain produces prices, without discretionary eligible bid volume forecasts.",
}
_LIVE_MODULES = (
    "strategy", "strategy_v2rs", "strategy_v2rb", "strategy_v2rd", "strategy_v2r", "strategy_v2", "strategy_v1",
    "strategy_v0", "_v2rb_core", "_v2r_core", "_v2_core", "_v1_core", "features", "fuel_live", "wind_level",
    "thermal_merit", "solar_geometry",
)
_STAGES = (
    ("demand_mw", "solar_mw", "wind_mw", "nuclear_offer_mw", "other_thermal_mw"),
    ("fossil_cleared_mw", "flex_cleared_mw"),
    ("da",),
    ("settlement",),
)


@dataclass(frozen=True)
class Counterpart:
    """An identified implementation's original-brief forecasts and provenance."""

    forecast: pd.Series
    source: str
    inputs: str
    training: str


class _TransferProblem(_ComponentProblem):
    def __init__(self, train, test, slot, alpha):
        super().__init__(train, test, slot, "production_transfer_confirmation", alpha)
        self._known.append(_PRODUCTION_FORECAST)


class _TransferForecast:
    DEFAULTS = {"production_slot": False}

    def __init__(self, name):
        self.name = name

    def fit_predict(self, split, params):
        column = _PRODUCTION_FORECAST if params["production_slot"] else TARGET_HATS[split.target_col]
        return split.test_df[column].to_numpy(dtype=float)


def _paired_accuracy(frame, cutoff, slot, alpha, runs_dir, *, variant=None):
    prior = frame.index < cutoff
    problem = _TransferProblem(frame.loc[prior], frame.loc[~prior], slot, alpha)
    name = f"grid_transfer_{slot}"
    if variant is not None:
        problem.name = f"grid_component_{slot}_{variant}_confirmation"
        name = f"{name}_{variant}"
    strategy = _TransferForecast(name)
    run_options = {"check_causality": True, "runs_dir": runs_dir}
    frozen, _ = run_evaluation(problem, strategy, note="grid-transfer:frozen", **run_options)
    production, _ = run_evaluation(
        problem, strategy, params={"production_slot": True}, baseline_run_id=frozen.run_id,
        note=f"grid-transfer:{variant or 'production-slot'}", **run_options,
    )
    return {"frozen": _evidence(frozen), "production": _evidence(production)}


def swap_projection(frame, slot, counterpart, groups, feeds):
    """Propagate one altered forecast through the original downstream daily fits."""
    if not counterpart.index.equals(frame.index):
        raise ValueError(f"Production forecast index differs from original deliveries for {slot}")
    query = frame.copy()
    if slot in _STRUCTURAL_OUTPUTS.values():
        from research.grid_model.curve_transfer import reprice_slot

        query = reprice_slot(query, feeds, slot, counterpart)
    query[TARGET_HATS[slot]] = counterpart
    stage = next(i for i, targets in enumerate(_STAGES) if slot in targets)
    for targets in _STAGES[stage + 1:]:
        for target in targets:
            query[TARGET_HATS[target]] = counterfactual_component(frame, target, groups[target], query)
    return query


def _evaluate_accuracy(frame, frozen, counterparts, unavailable, selector, feeds, runs_dir):
    """Compare each cleanly reproduced target on the identical frozen confirmation period."""
    _validate_hours(frame)
    cutoff = _cutoff(frame, frozen["selection_days"])
    if not (frame.index < cutoff).any() or not (frame.index >= cutoff).any():
        raise ValueError("Production transfer requires the frozen confirmation interval")
    if (set(counterparts) | set(unavailable)) != set(TARGET_HATS) or set(counterparts) & set(unavailable):
        raise ValueError("Each model slot needs exactly one production counterpart or explicit limitation")
    report = {
        "production_origin": PINNED_ORIGIN,
        "active_selector": selector,
        "confirmation_start_utc": cutoff.isoformat(),
        "confirmation_stop_utc_exclusive": (frame.index[-1] + pd.Timedelta(hours=1)).isoformat(),
        "unavailable_slots": dict(unavailable),
        "compared_slots": {},
    }
    swaps = {}
    alpha = 0.05 / max(1, len(counterparts))
    for slot, counterpart in counterparts.items():
        if not counterpart.forecast.index.equals(frame.index):
            raise ValueError(f"Production forecast index differs from original deliveries for {slot}")
        if not np.isfinite(counterpart.forecast.loc[cutoff:].to_numpy(dtype=float)).all():
            report["unavailable_slots"][slot] = "Active forecast could not be reproduced for all confirmation hours."
            continue
        evidence = _paired_accuracy(frame.assign(**{_PRODUCTION_FORECAST: counterpart.forecast}),
                                    cutoff, slot, alpha, runs_dir)
        finite = np.isfinite(counterpart.forecast.to_numpy(dtype=float))
        replay_forecast = counterpart.forecast.where(finite, frame[TARGET_HATS[slot]])
        swaps[slot] = swap_projection(frame, slot, replay_forecast, frozen["groups"], feeds)
        report["compared_slots"][slot] = {
            "source": counterpart.source,
            "inputs": counterpart.inputs,
            "training": counterpart.training,
            "preconfirmation_hours_using_frozen_forecast": int((~finite).sum()),
            "accuracy": evidence,
        }
    return report, swaps


def evaluate_transfer(
    frame: pd.DataFrame, frozen: dict, counterparts: dict[str, Counterpart], unavailable: dict[str, str],
    selector: dict, official: Path, feeds: Path, outdir: Path, runs_dir: Path,
) -> dict:
    """Run direct accuracy and one-slot trading comparisons against the frozen model."""
    report, swaps = _evaluate_accuracy(frame, frozen, counterparts, unavailable, selector, feeds, runs_dir)
    report["trading_calibration"] = (
        "The frozen paired-error order policy is unchanged. Each comparison rebuilds matured "
        "forecast errors from its walk-forward price forecasts and uses the common auction parity sample. "
        "Physical swaps alter the net-load shift used to reprice matured curves. Downstream fits retain "
        "their frozen training inputs and coefficients."
    )
    path = outdir / "production_transfer.json"
    _write_json(path, report)
    for slot, query in swaps.items():
        report["compared_slots"][slot]["trading"] = evaluate_trade_variant(
            query, official, feeds, frozen["selection_days"], outdir, runs_dir,
            variant=f"production_{slot}",
        )["confirmation"]
        _write_json(path, report)
    return report


def _source_modules(repo):
    files = {f"bot/{name}.py": Path(find_spec(f"bot.{name}").origin) for name in _LIVE_MODULES}
    files["bot/run.py"] = files["bot/strategy.py"].with_name("run.py")
    digests = {}
    for relative, file in files.items():
        pinned = subprocess.check_output(["git", "-C", str(repo), "show", f"{PINNED_ORIGIN}:{relative}"])
        if file.read_bytes() != pinned:
            raise ValueError(f"Loaded {relative} differs from pinned production origin.")
        digests[relative] = sha256(pinned).hexdigest()
    default_environment = {key: value for key, value in os.environ.items()
                           if not key.startswith(("SF_V2", "SF_V1"))}
    with patch.dict(os.environ, default_environment, clear=True):
        modules = {name: import_module(f"bot.{name}") for name in _LIVE_MODULES}
    return modules, digests


def _verified_archive(archive: Path, first_gate: pd.Timestamp) -> dict:
    manifest_path = archive / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if archive.name != _ARCHIVE or pd.Timestamp(manifest["visibility_cutoff_utc"]) >= first_gate:
        raise ValueError("Expected the original archive censored before all replay gates.")
    categories = {"prices_hourly", "forecasts", "thermal_notices", "commodity_quotes"}
    for category in categories:
        entries = [item for item in manifest["files"] if item["category"] == category]
        paths = {archive / item["path"] for item in entries}
        if not entries or paths != set((archive / category).glob("*.parquet")):
            raise ValueError(f"Archive files differ from its manifest in {category}.")
        for item in entries:
            if _digest(archive / item["path"]) != item["sha256"]:
                raise ValueError(f"Archive hash mismatch for {item['path']}.")
            if category == "prices_hourly" and pd.Timestamp(item["max_time"]) >= first_gate:
                raise ValueError("Archive price targets overlap the replay's information windows.")
    return {"directory": archive.name, "manifest_sha256": _digest(manifest_path),
            "visibility_cutoff_utc": manifest["visibility_cutoff_utc"]}


def _feed_rows(path, key, gate):
    payload = _read(path)
    if str(payload["game_id"]) != GAME or payload.get("history_revision", 0) != 0:
        raise ValueError(f"Unexpected game or history revision in {path}.")
    rows = payload["rows"]
    known = pd.to_datetime([row[key] for row in rows], utc=True, format="mixed") <= gate
    return [row for row, available in zip(rows, known, strict=True) if available]


def _notice_source(feeds):
    start = pd.Timestamp(START, tz="UTC")
    day_length = pd.Timedelta(days=1)

    @lru_cache(maxsize=3)
    def read(chunk):
        path = feeds / f"{chunk.date()}-notices.json.gz"
        return _feed_rows(path, "published_utc", pd.Timestamp.max.tz_localize("UTC"))

    def latest(day, gate):
        # The runner requests D−1 through D, including outages due back before midnight.
        previous = max(start, day - day_length)
        chunks = {start + ((value - start).days // 3) * 3 * day_length for value in (previous, day)}
        dedup = {(row["event_id"], row["version"]): row for chunk in sorted(chunks) for row in read(chunk)}
        known = [row for row in dedup.values() if pd.Timestamp(row["published_utc"]) <= gate]
        events = {
            row["event_id"] for row in known
            if pd.Timestamp(row["start_utc"]) < day + day_length
            and pd.Timestamp(row["end_utc"]) > day - day_length
        }
        return [row for row in known if row["event_id"] in events]

    return latest


def _actual_mw(modules, day, gate):
    core, v1, v2 = (modules[name] for name in ("_v2_core", "_v1_core", "strategy_v2"))
    cutoff = min(gate.value, int(core.training_arrays()["t"].max()) + 1)
    extras = all(key in day and day[key].notna().all() for key in core.EXTRA_COLS)
    model = core.fitted(cutoff, extras, v2.LAM)
    with_blend = core.with_da_view(day)
    included_extras = [key for key in core.EXTRA_COLS if key in model["I_names"]]
    features = core.imbalance_features(with_blend, included_extras).loc[:, model["I_names"]].to_numpy()
    return {
        target: with_blend[f"{tech}_da"].to_numpy()
        + 1_000 * v1.ridge_predict(model["imb"][list(core.TARGETS).index(tech)], features)
        for tech, target in _STRUCTURAL_OUTPUTS.items()
    }


def _production_forecasts(frame, official, feeds, archive, repo, *, extra_components=None):
    archive_info = _verified_archive(archive, frame["gate_utc"].iloc[0])
    modules, digests = _source_modules(repo)
    selector = modules["strategy"]
    core, drift, hourly = (modules[name] for name in ("_v2_core", "_v2rb_core", "strategy_v2rd"))
    selector_info = {
        "name": selector.NAME,
        "source_chain": "bot/run.py → bot/strategy.py → strategy_v2rs → strategy_v2rb → strategy_v2r",
        "source_sha256": digests,
        "configuration": "Pinned source defaults in an isolated process. The historical writer's environment, "
                         "service configuration and per-round feed failures are unverified.",
        "comparison_scope": "Retrospective code comparison on date-censored inputs. The pinned policy includes "
                            "settings chosen using delivery periods overlapping the confirmation window.",
        "archive": archive_info,
        "settings": {
            "wind_level": selector.WIND_LEVEL,
            "thermal_merit": selector.THERMAL_MERIT,
            "fuel_limits": selector.FUEL_LIMITS,
            "drift_k": modules["strategy_v2rb"].K,
            "geometry_solar": modules["strategy_v2rb"].SOLAR,
            "utc_hour_bias_days": hourly.HOUR_DAYS,
            "night_off_utc": sorted(selector.NIGHT_OFF_UTC),
            "size_beta": selector.SIZE_BETA,
        },
        "state": "Drift and hour-bias caches rebuilt from chronologically released observations and original briefs. "
                 "Existing writer caches and retrospectively generated drift seeds are excluded.",
    }
    dates = frame.index[::24].normalize()
    forecast_paths = [feeds / f"{day.date()}-forecasts.json.gz" for day in dates]
    for path in forecast_paths:
        if not path.is_file():
            raise ValueError(f"Missing captured original forecast response {path.name}.")
    selector_info["forecast_feeds_sha256"] = _manifest_digest((path.name, path) for path in forecast_paths)

    notices = _notice_source(feeds)
    columns = [*_STRUCTURAL_OUTPUTS.values(), "da", "spread_hat", "ladder_cap_mw", "settlement"]
    forecast = pd.DataFrame(np.nan, index=frame.index, columns=columns)
    actual_tape = pd.DataFrame({
        "delivery_utc": frame.index, "da": frame["da"].to_numpy(),
        "spread": frame["settlement"].to_numpy() - frame["da"].to_numpy(),
    })
    recorded = []
    order_books = []
    missing_slots = []
    no_forecast_rows = []
    empty_state = pd.Series(dtype=float, index=pd.DatetimeIndex([], tz="UTC"))
    with ExitStack() as stack:
        for module, name, value in (
            (core, "_archive", lambda: archive),
            (drift, "live_file", lambda: None), (drift, "_seed", lambda: empty_state),
            (drift, "_live", {}), (drift, "_loaded", False),
            (hourly, "dhat_file", lambda: None), (hourly, "_DHAT", {}), (hourly, "_loaded", False),
            (hourly, "_HOUR_SHIFT", {}), (selector, "_live_writer", False),
            (selector, "_log_traded_shat", lambda brief, calls: recorded.extend(calls)),
        ):
            stack.enter_context(patch.object(module, name, value))

        history = core.history_frame()
        archive_tape = pd.DataFrame({"delivery_utc": history.index, "da": history["day_ahead_price_eur_mwh"].to_numpy(),
                                     "spread": history["spread_eur_mwh"].to_numpy()}).dropna()
        for i, (day, forecast_path) in enumerate(zip(dates, forecast_paths, strict=True)):
            raw = _read(official / f"{day.date()}.json.gz")
            if raw["game"] != GAME or raw["revision"] != 0 or raw["brief"].get("voided_by"):
                raise ValueError(f"Original opening identity mismatch on {day.date()}.")
            brief = dict(raw["brief"])
            gate = pd.Timestamp(brief["simulated_gate_at"])
            expected = frame.index[i * 24:(i + 1) * 24]
            if not pd.DatetimeIndex(pd.to_datetime(brief["products"], utc=True)).equals(expected):
                raise ValueError(f"Original opening product grid differs on {day.date()}.")
            if not (frame.loc[expected, "gate_utc"] == gate).all():
                raise ValueError(f"Original opening gate differs on {day.date()}.")
            brief["products"] = expected.to_list()
            forecasts = _feed_rows(forecast_path, "create_date_utc", gate)
            if forecasts:
                brief["_forecasts"], brief["_notices"] = forecasts, notices(day, gate)
            else:
                no_forecast_rows.append(str(day.date()))
            cut = frame.index.searchsorted(gate - HOUR, side="right")
            tape = pd.concat([archive_tape, actual_tape.iloc[:cut]], ignore_index=True)
            recorded.clear()
            orders = selector.decide(brief, tape)
            order_books.append({"day": str(day.date()), "orders": orders})
            if len(recorded) != len(expected):
                missing_slots.append(str(day.date()))
                continue
            frame_for_day = modules["strategy_v2"].day_frame(brief, tape)
            if frame_for_day is None:
                missing_slots.append(str(day.date()))
                continue
            if not pd.DatetimeIndex(frame_for_day["delivery_utc"]).equals(expected):
                raise ValueError(f"Production model returned a misaligned grid on {day.date()}.")
            physical = _actual_mw(modules, frame_for_day, gate)
            if extra_components is not None:
                physical.update(extra_components(modules, frame_for_day, gate))
            for target, values in physical.items():
                forecast.loc[expected, target] = values
            spread, anchor, cap = np.asarray(recorded, dtype=float).T
            forecast.loc[expected, "da"] = anchor
            forecast.loc[expected, "spread_hat"] = spread
            forecast.loc[expected, "ladder_cap_mw"] = cap
            forecast.loc[expected, "settlement"] = anchor + spread
            if (i + 1) % 30 == 0:
                print(f"Production forecasts through {day.date()}", flush=True)

    selector_info["no_forecast_rows_days"] = no_forecast_rows
    selector_info["unaligned_or_fallback_days"] = missing_slots
    return forecast, order_books, selector_info


def _counterparts(forecast, selector):
    inputs = (
        "Pinned original opening outlook, official forecast and outage revisions issued by the simulated gate, "
        "and only price rows with products ended by that gate."
    )
    training = f"Original pre-replay archive {selector['archive']['directory']} with the production fit and penalties."
    counterparts = {
        target: Counterpart(forecast[target], f"bot/_v2_core.py active {tech} imbalance ridge plus DA provider blend (MW).",
                            inputs, training)
        for tech, target in _STRUCTURAL_OUTPUTS.items()
    }
    counterparts["da"] = Counterpart(
        forecast["da"], "Active v2 DA ridge with v2rd trailing UTC-hour bias as used by the selector's order ladder.",
        inputs, training,
    )
    counterparts["settlement"] = Counterpart(
        forecast["settlement"], "Implied RT price from the active ladder anchor plus the active adjusted spread.",
        inputs, training,
    )
    return counterparts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--study-dir", type=Path, required=True)
    parser.add_argument("--official", type=Path, required=True)
    parser.add_argument("--feeds", type=Path, required=True)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--pinned-repo", type=Path, required=True)
    args = parser.parse_args()
    study_dir = args.study_dir
    frozen = json.loads((study_dir / "frozen.json").read_text(encoding="utf-8"))
    if not (study_dir / "trading.json").is_file():
        raise ValueError("Complete the isolated frozen auction comparison before production transfer.")
    source = study_dir / "panel_predictions.parquet"
    metadata = json.loads(source.with_suffix(".json").read_text(encoding="utf-8"))
    if metadata["key"] != frozen or metadata["sha256"] != _digest(source):
        raise ValueError("Frozen panel predictions differ from their recorded hash or configuration.")
    frame = pd.read_parquet(source)
    expected = pd.date_range(START, STOP, inclusive="left", freq="h", tz="UTC")
    if not frame.index.equals(expected):
        raise ValueError("Frozen panel predictions differ from the original replay window.")
    forecast, orders, selector = _production_forecasts(frame, args.official, args.feeds, args.archive, args.pinned_repo)
    forecast_path = study_dir / "production_forecasts.parquet"
    orders_path = study_dir / "production_orders.jsonl.gz"
    forecast.to_parquet(forecast_path)
    with gzip.open(orders_path, "wt", encoding="utf-8", compresslevel=1) as dest:
        for book in orders:
            dest.write(json.dumps(book, default=str, allow_nan=False) + "\n")
    selector["production_forecasts_sha256"] = _digest(forecast_path)
    selector["production_orders_sha256"] = _digest(orders_path)
    _write_json(study_dir / "production_provenance.json", selector)
    evaluate_transfer(frame, frozen, _counterparts(forecast, selector), _UNAVAILABLE, selector,
                      args.official, args.feeds, study_dir, Path(frozen["provenance"]["runs_dir"]))


if __name__ == "__main__":
    main()
