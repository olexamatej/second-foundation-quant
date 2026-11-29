"""Replay ew5-nel-8-44 with its native 40 and a registered alternative night target."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from io import BytesIO
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
import pandas as pd

from research.grid_model import recenter, trading, transfer
from research.grid_model.extension_eval import _pnl_evidence
from research.grid_model.panel import START
from research.grid_model.predict import _validate_orders
from research.grid_model.price_sizing import _trimmed_window
from research.grid_model.spread_veto import _ActualBookReplay, _actual_actions, _evidence
from research.grid_model.study import _digest, _read_json, _write_json
from research.grid_model.upgrade_execution import _paired
from sf_harness.evaluator import run_evaluation


ORIGIN = "2a9c2b44c8ef4264b597bfe5fba0d05df1b33e7a"
_VERSION = "ew5-nel-8-44"
_NIGHT = 6
_NATIVE = 40.0
_DEFAULT_CANDIDATE = 60.0
_CANDIDATES = (50.0, _DEFAULT_CANDIDATE)


def _stamp(value: str) -> pd.Timestamp:
    stamp = pd.to_datetime(value, utc=True)
    if stamp != stamp.normalize():
        raise ValueError("Use UTC delivery dates.")
    return stamp


def _frame(panel: Path, end: pd.Timestamp, columns: list[str]) -> pd.DataFrame:
    frame = pd.read_parquet(panel, columns=columns, filters=[("delivery_utc", "<", end.to_pydatetime())])
    first = pd.Timestamp(START, tz="UTC")
    expected = pd.date_range(first, end, inclusive="left", freq="h", unit=frame.index.unit)
    if end <= first or not frame.index.equals(expected):
        raise ValueError("The production replay requires the complete original UTC opening history from 2025-07-31.")
    return frame


def _market_hash(frame: pd.DataFrame) -> str:
    rows = pd.util.hash_pandas_object(frame[["da", "settlement", "gate_utc"]], index=True).to_numpy()
    return sha256(rows.tobytes()).hexdigest()


def _name(value: float) -> str:
    return f"night_{value:g}"


def _arms(candidate: float) -> tuple[float, float]:
    if candidate not in _CANDIDATES:
        raise ValueError("Use a registered candidate night target, 50 or 60 MW/z.")
    return _NATIVE, candidate


def _worker(panel: Path, official: Path, feeds: Path, archive: Path, repo: Path, out: Path,
            end: pd.Timestamp, night_mw: float) -> None:
    if night_mw not in (_NATIVE, *_CANDIDATES):
        raise ValueError("Use a registered night target, 40, 50 or 60 MW/z.")
    frame = _frame(panel, end, ["da", "settlement", "gate_utc"])
    source_modules = transfer._source_modules
    gates = {}
    with TemporaryDirectory(prefix="sf-prod-night-state-") as dirname:
        state = Path(dirname)

        def sources(path):
            modules, digests = source_modules(path)
            selector, mm = modules["strategy"], modules["strategy_rhat_mm"]
            if (mm.VERSION != _VERSION or selector.NIGHT_JUMP_MW_PER_Z != _NATIVE or
                    selector.JUMP_MW_PER_Z != 80 or selector.RHAT_UNIFIED_ALPHA != 0.60 or
                    selector.RHAT_MM_JUMP or selector.RHAT_BLEND or set(selector.NIGHT_OFF_UTC) != set(range(_NIGHT))):
                raise ValueError("The verified source defaults do not match the registered unified production arm.")
            selector.NIGHT_JUMP_MW_PER_Z = night_mw
            native_decide, native_unified = selector.decide, mm.decide_unified
            native_wind, native_load = selector.wind_jump_z, mm.load_f2_jump_z
            native_mm_ladder = mm.convex_mm_ladder
            wind_log, load_log = state / "wind_h23.json", state / "load_h23.json"
            staged = None
            v2 = modules["strategy_v2"]
            native_frame = v2.day_frame
            saved_inputs, saved_frame = None, None

            def day_frame(brief, spreads):
                nonlocal saved_inputs, saved_frame
                if saved_inputs is None or brief is not saved_inputs[0] or spreads is not saved_inputs[1]:
                    saved_frame = native_frame(brief, spreads)
                    saved_inputs = brief, spreads
                return None if saved_frame is None else saved_frame.copy(deep=True)

            def wind(brief, store=False):
                value = native_wind(brief, path=wind_log, store=True)
                staged["wind_z"] = value
                return value

            def load(brief, store=False):
                value = native_load(brief, path=load_log, store=True)
                staged["load_f2_z"] = value
                return value

            def convex(center, *args, **kwargs):
                staged["fair_value_centers"].append(float(center))
                return native_mm_ladder(center, *args, **kwargs)

            def unified(brief, spreads, q_target_by_product, *args, **kwargs):
                staged["q_target_mw"] = [float(q_target_by_product.get(product, 0.0)) for product in brief["products"]]
                staged["alpha"] = float(kwargs["alpha"])
                orders = native_unified(brief, spreads, q_target_by_product, *args, **kwargs)
                staged["unified_book"] = bool(orders)
                return orders

            def decide(brief, spreads):
                nonlocal staged
                day = str(brief["delivery_day"])[:10]
                if staged is not None:
                    return native_decide(brief, spreads)
                gate = pd.Timestamp(brief["simulated_gate_at"])
                latest = spreads["delivery_utc"].max()
                if pd.notna(latest) and latest + pd.Timedelta(hours=1) > gate:
                    raise ValueError(f"An outcome was supplied before release at the {day} gate.")
                staged = {"fair_value_centers": [], "q_target_mw": None, "unified_book": False,
                          "latest_market_hour": latest.isoformat() if pd.notna(latest) else None}
                try:
                    # Restore the source's previous-brief load fallback even across early cold-start gates.
                    # The temporary file is seeded only by the original briefs as they arrive.
                    load(brief)
                    orders = native_decide(brief, spreads)
                    gates[day] = staged
                    return orders
                finally:
                    staged = None

            selector.wind_jump_z, selector.decide = wind, decide
            mm.load_f2_jump_z, mm.convex_mm_ladder, mm.decide_unified = load, convex, unified
            v2.day_frame = day_frame
            return modules, digests

        with patch.object(transfer, "PINNED_ORIGIN", ORIGIN), patch.object(transfer, "_source_modules", sources), \
                patch.object(transfer, "_LIVE_MODULES", (*transfer._LIVE_MODULES, "strategy_rhat_mm")), \
                patch.object(transfer, "_actual_mw", lambda *_: {}), \
                (out / f"{_name(night_mw)}_capture.log").open("w", encoding="utf-8") as log, redirect_stdout(log):
            _, books, provenance = transfer._production_forecasts(frame, official, feeds, archive, repo)

    dates = frame.index[::24].strftime("%Y-%m-%d").tolist()
    if list(gates) != dates or [entry["day"] for entry in books] != dates:
        raise ValueError("The selector did not produce one ordered book per archived gate.")
    if not any(value["unified_book"] for value in gates.values()):
        raise ValueError("The unified EW5 branch emitted no captured books.")
    tape = out / f"{_name(night_mw)}_orders.jsonl.gz"
    with gzip.open(tape, "wt", encoding="utf-8", compresslevel=1) as stream:
        for entry in books:
            stream.write(json.dumps(entry, default=str, allow_nan=False) + "\n")
    for audit in gates.values():
        audit["fair_value_centers"] = [value if np.isfinite(value) else None for value in audit["fair_value_centers"]]
    provenance.update({
        "selector_commit": ORIGIN, "execution_version": _VERSION, "night_jump_mw_per_z": night_mw,
        "orders_sha256": _digest(tape), "market_tape_sha256": _market_hash(frame),
        "official_manifest_sha256": _digest(official / "manifest.json"), "stop_utc_exclusive": end.isoformat(),
        "state": "Source-default cold replay. V2 drift, bias and EW5 raw price caches rebuild chronologically; "
                 "wind and load H23 snapshots derive from earlier original briefs. Historical runtime process state "
                 "and environment overrides are unverified.",
        "gates": gates,
    })
    _write_json(out / f"{_name(night_mw)}_provenance.json", provenance)


def capture(panel: Path, official: Path, feeds: Path, archive: Path, repo: Path, out: Path, *, stop: str,
            candidate: float = _DEFAULT_CANDIDATE) -> None:
    end = _stamp(stop)
    arms = _arms(candidate)
    out.mkdir(parents=True, exist_ok=True)
    project = Path(__file__).resolve().parents[2]
    with TemporaryDirectory(prefix="sf-prod-night-source-") as dirname:
        snapshot = Path(dirname)
        bot_archive = subprocess.check_output([
            "git", "-C", str(repo), "archive", "--format=tar", "--prefix=bot/", f"{ORIGIN}:bot",
        ])
        with tarfile.open(fileobj=BytesIO(bot_archive)) as files:
            files.extractall(snapshot, filter="data")
        history = snapshot / "data" / "history"
        history.mkdir(parents=True)
        (history / archive.name).symlink_to(archive.resolve(), target_is_directory=True)
        env = {key: value for key, value in os.environ.items() if not key.startswith("SF_")}
        env["PYTHONPATH"] = os.pathsep.join(filter(None, (str(snapshot), str(project), env.get("PYTHONPATH"))))
        env["OPENBLAS_NUM_THREADS"] = "1"
        env["OMP_NUM_THREADS"] = "1"
        def replay(value):
            subprocess.run([
                sys.executable, "-P", "-m", "research.grid_model.prod_night_tranche", "--snapshot-worker",
                *(str(path.resolve()) for path in (panel, official, feeds, archive, repo, out)), end.isoformat(), str(value),
            ], env=env, check=True)
        # Independent, closed-world process state for each arm. Share immutable source and archive files only.
        with ThreadPoolExecutor(max_workers=2) as executor:
            forecasts = [executor.submit(replay, value) for value in arms]
            for forecast in forecasts:
                forecast.result()


def _products(book: list[dict]) -> tuple[list[dict], ...]:
    hourly = tuple([] for _ in range(trading._HOURS))
    for order in book:
        hourly[pd.Timestamp(order["delivery_utc"]).tz_convert("UTC").hour].append(order)
    return hourly


def _gate_audit(day: str, native: list[dict], candidate: list[dict], observed: tuple, provenance: dict,
                candidate_mw: float) -> dict:
    base = provenance[_NATIVE]["gates"][day]
    altered = provenance[candidate_mw]["gates"][day]
    if any(base.get(key) != altered.get(key) for key in ("wind_z", "load_f2_z", "latest_market_hour", "alpha")):
        raise ValueError(f"The paired source gates differed beyond the night-MW setting on {day}.")
    native_signatures = [recenter._signature(book) for book in _products(native)]
    candidate_signatures = [recenter._signature(book) for book in _products(candidate)]
    actual_signatures = [recenter._signature(book) for book in observed]
    changed = [i for i, (old, new) in enumerate(zip(native_signatures, candidate_signatures, strict=True)) if old != new]
    if any(hour >= _NIGHT for hour in changed):
        raise ValueError(f"The final daytime books differ on {day}: {changed}.")
    actual_matches = [i for i, (old, actual) in enumerate(zip(native_signatures, actual_signatures, strict=True)) if old == actual]
    target_changed, center_changed = [], []
    if base["q_target_mw"] is not None and altered["q_target_mw"] is not None:
        q_delta = np.asarray(altered["q_target_mw"]) - np.asarray(base["q_target_mw"])
        if q_delta.shape != (trading._HOURS,) or np.any(np.abs(q_delta[_NIGHT:]) > 1e-9):
            raise ValueError(f"The unified daytime targets differ on {day}.")
        target_changed = np.flatnonzero(np.abs(q_delta) > 1e-9).tolist()
        if base["unified_book"] and altered["unified_book"]:
            old = np.asarray(base["fair_value_centers"], dtype=float)
            new = np.asarray(altered["fair_value_centers"], dtype=float)
            valid = np.isfinite(old) & np.isfinite(new)
            if old.shape != q_delta.shape or new.shape != q_delta.shape or not valid.all():
                raise ValueError(f"Missing unified center trace on {day}.")
            centers = new - old
            np.testing.assert_allclose(centers, base["alpha"] * q_delta, rtol=0, atol=1e-8,
                                       err_msg=f"The fair-value shift must equal alpha × target shift on {day}.")
            center_changed = np.flatnonzero(np.abs(centers) > 1e-9).tolist()
    return {
        "day": day, "unified_native": base["unified_book"], "unified_candidate": altered["unified_book"],
        "wind_z": base.get("wind_z"), "night_target_changed_hours": target_changed,
        "night_fair_value_changed_hours": center_changed, "night_book_changed_hours": changed,
        "fair_value_moved_without_book_change_hours": sorted(set(center_changed) - set(changed)),
        "actual_native_matching_hours": actual_matches, "actual_native_full_day_match": len(actual_matches) == trading._HOURS,
    }


class _NightTranchePolicy:
    name = "grid_ew5_nel_production_night_tranche"

    def __init__(self, fields: dict[float, list[str]], candidate: float) -> None:
        self.fields = fields
        self.candidate = candidate
        self.flag = _name(candidate)
        self.DEFAULTS = {self.flag: False}

    def fit_predict(self, split, params) -> np.ndarray:
        value = self.candidate if params[self.flag] else _NATIVE
        test = split.test_df
        return test[self.fields[value]].to_numpy(dtype=float).reshape(len(test), -1, 3)


def _evidence_with_windows(result, baseline, windows: dict) -> dict:
    evidence = _evidence(result, baseline)
    gains = pd.Series(evidence["daily_delta_eur"])
    dates = pd.to_datetime(gains.index, utc=True)
    evidence["by_window"] = {
        label: _trimmed_window(gains.loc[(dates >= start) & (dates < end)]) for label, (start, end) in windows.items()
    }
    return evidence


def score(panel: Path, official: Path, feeds: Path, runs: Path, out: Path, *, start: str, stop: str,
          break_at: str | None = None, candidate: float = _DEFAULT_CANDIDATE) -> dict:
    arms = _arms(candidate)
    first, end = _stamp(start), _stamp(stop)
    if first >= end:
        raise ValueError("Expected an ordered UTC window.")
    windows = {"all": (first, end)}
    if break_at is not None:
        split_at = _stamp(break_at)
        if not first < split_at < end:
            raise ValueError("The paired window break must fall inside the scored dates.")
        windows |= {"initial": (first, split_at), "latest": (split_at, end)}
    columns = [*trading._FEATURES[:-1], "da", "settlement", "team_mwh"]
    frame = _frame(panel, end, columns)
    market_hash, manifest_hash = _market_hash(frame), _digest(official / "manifest.json")
    provenance, books = {}, {}
    for value in arms:
        tape = out / f"{_name(value)}_orders.jsonl.gz"
        info = _read_json(out / f"{_name(value)}_provenance.json")
        expected = {"selector_commit": ORIGIN, "execution_version": _VERSION, "night_jump_mw_per_z": value,
                    "orders_sha256": _digest(tape), "market_tape_sha256": market_hash,
                    "official_manifest_sha256": manifest_hash, "stop_utc_exclusive": end.isoformat()}
        if any(info[key] != recorded for key, recorded in expected.items()):
            raise ValueError(f"The captured {value:g} MW/z book does not match the pinned sources and stop date.")
        provenance[value], books[value] = info, recenter._index_order_tape(tape)
    for key in ("source_sha256", "forecast_feeds_sha256", "archive", "no_forecast_rows_days"):
        if provenance[_NATIVE][key] != provenance[candidate][key]:
            raise ValueError(f"Captured arms have different provenance for {key}.")

    forecast_rows = frame.loc[frame.index >= first]
    test, replayed, receipt_audit = trading._prepare_cached(forecast_rows, official, feeds, out)
    paired, audit = {}, []
    for (day, rows), receipt in zip(test.groupby(test.index.normalize(), sort=False), receipt_audit, strict=True):
        day_id = str(day.date())
        entry = {"day": day_id, "receipt": receipt, "reason": None}
        if day not in replayed:
            entry["reason"] = receipt["reason"] or "Original receipt parity unavailable."
        elif any(day_id not in books[value] for value in books):
            entry["reason"] = "Missing captured EW5 selector book."
        else:
            brief = trading._gate_brief(rows)
            for value in books:
                _validate_orders(books[value][day_id], brief, rows.index)
            replay = replayed[day]
            entry.update(_gate_audit(day_id, books[_NATIVE][day_id], books[candidate][day_id],
                                     replay.old_orders, provenance, candidate))
            paired[day] = replay
        audit.append(entry)
    _write_json(out / "prod_night_tranche_audit.json", {"days": audit})
    if not paired:
        raise ValueError("No dates passed receipt parity with paired captured books.")

    test = test.loc[test.index.normalize().isin(paired)].copy()
    fields = {}
    for value, tape in books.items():
        actions, original_fields = _actual_actions(test, tape)
        renamed = {field: field.replace("order_actual_", f"order_{_name(value)}_") for field in original_fields}
        test = test.join(actions.rename(columns=renamed))
        fields[value] = [renamed[field] for field in original_fields]
    train = test.iloc[:0]
    periods = [day.strftime("%Y-%m-%d") for day in paired]
    phase = f"prod_night_tranche_{first:%Y%m%d}_{end:%Y%m%d}"
    options = {"zone": "dev", "runs_dir": runs, "check_causality": True}
    receipt, _ = run_evaluation(
        trading._TradingProblem(train, test, paired, phase, 0., True, {}, True),
        trading._ReceiptReference(), note="grid-prod-night-tranche:actual-receipts", **options,
    )
    _paired(receipt, periods, runs)

    policy, cache, scenarios = _NightTranchePolicy(fields, candidate), {}, {}
    for impact in trading._SCENARIOS:
        problem = _ActualBookReplay(train, test, paired, phase, impact, False, cache, False)
        native, _ = run_evaluation(
            problem, policy, baseline_run_id=receipt.run_id, note=f"grid-prod-night-tranche:40-vs-receipts:K={impact:g}", **options,
        )
        _paired(native, periods, runs)
        compared, scores = {}, None
        for label, baseline in (("native_40", native), ("actual_receipts", receipt)):
            result, _ = run_evaluation(
                problem, policy, params={policy.flag: True}, baseline_run_id=baseline.run_id,
                note=f"grid-prod-night-tranche:{candidate:g}-vs-{label}:K={impact:g}", **options,
            )
            _paired(result, periods, runs)
            if scores is not None and scores != result.period_scores:
                raise ValueError(f"The {candidate:g} MW/z candidate PnL changed across paired baselines.")
            compared[label] = _evidence_with_windows(result, baseline, windows)
            scores = result.period_scores
        scenarios[str(impact)] = {"night_40_vs_actual_receipts": _evidence_with_windows(native, receipt, windows),
                                  policy.flag: compared}

    window_audits = {}
    for label, (lo, hi) in windows.items():
        entries = [entry for entry in audit if entry["reason"] is None and lo <= pd.Timestamp(entry["day"], tz="UTC") < hi]
        window_audits[label] = {
            "requested_days": int((hi - lo).days), "paired_days": len(entries),
            "both_unified_days": sum(entry["unified_native"] and entry["unified_candidate"] for entry in entries),
            "night_target_changed_hours": sum(len(entry["night_target_changed_hours"]) for entry in entries),
            "night_fair_value_changed_hours": sum(len(entry["night_fair_value_changed_hours"]) for entry in entries),
            "night_book_changed_hours": sum(len(entry["night_book_changed_hours"]) for entry in entries),
            "fair_value_moved_without_book_change_hours": sum(len(entry["fair_value_moved_without_book_change_hours"]) for entry in entries),
            "actual_native_matching_hours": sum(len(entry["actual_native_matching_hours"]) for entry in entries),
            "actual_native_matching_days": sum(entry["actual_native_full_day_match"] for entry in entries),
        }
    report = {
        "selector_commit": ORIGIN, "execution_version": _VERSION, "night_mw_per_wind_z": {"native": _NATIVE, "candidate": candidate},
        "mechanic": "Set only the original night MW/z target inside the published production entrypoint. "
                    "Unified execution retains alpha=0.60, the separate NEL night wind EUR term and the source ladder.",
        "comparison_scope": "Source-default chronological cold replay of both books. Actual settled receipts are a separate "
                            "benchmark. Price availability uses the archived simulated gate and product end time, without "
                            "official API arrival timestamps for each price observation.",
        "source_book_sha256": {_name(value): provenance[value]["orders_sha256"] for value in books},
        "windows": {label: {"start_utc": lo.isoformat(), "stop_utc_exclusive": hi.isoformat(), **window_audits[label]}
                    for label, (lo, hi) in windows.items()},
        "excluded_days": [entry for entry in audit if entry["reason"] is not None],
        "actual_receipts": _pnl_evidence(receipt),
        "scenarios": scenarios,
    }
    _write_json(out / "prod_night_tranche.json", report)
    return report


def main() -> None:
    if len(sys.argv) == 10 and sys.argv[1] == "--snapshot-worker":
        _worker(*map(Path, sys.argv[2:8]), _stamp(sys.argv[8]), float(sys.argv[9]))
        return
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="stage", required=True)
    capture_parser = commands.add_parser("capture", help="Reconstruct the source-default and alternative night books offline.")
    score_parser = commands.add_parser("score", help="Re-clear both books on the original, receipt-verified auctions.")
    for stage, extra in ((capture_parser, ("archive", "repo")), (score_parser, ("runs",))):
        for flag in ("panel", "official", "feeds", "out", *extra):
            stage.add_argument(f"--{flag}", type=Path, required=True)
        stage.add_argument("--stop", required=True, help="Exclusive UTC delivery date.")
        stage.add_argument("--candidate", type=float, choices=_CANDIDATES, default=_DEFAULT_CANDIDATE,
                           help="Alternative night target in MW per z-score (default: 60).")
    score_parser.add_argument("--start", required=True)
    score_parser.add_argument("--break-at", help="UTC delivery date of a second paired window.")
    args = parser.parse_args()
    if args.stage == "capture":
        capture(args.panel, args.official, args.feeds, args.archive, args.repo, args.out,
                stop=args.stop, candidate=args.candidate)
    else:
        score(args.panel, args.official, args.feeds, args.runs, args.out,
              start=args.start, stop=args.stop, break_at=args.break_at, candidate=args.candidate)


if __name__ == "__main__":
    main()
