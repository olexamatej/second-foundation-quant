"""Reconstruct the later Round 3 selector as a retrospective offline comparator."""

from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import replace
from io import BytesIO
import gzip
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
from research.grid_model.policy_cross import _LadderReplay
from research.grid_model.predict import _validate_orders
from research.grid_model.study import _digest, _read_json, _write_json
from research.grid_model.upgrade_execution import _paired, _window_stats
from sf_harness.evaluator import run_evaluation
from sf_harness.store import load_summary


ORIGIN = "9b3d97f5cb830d357481c1e7825e1402e1ab9b72"
_SELECTOR_PINS = (ORIGIN, "e2fc631e4830f006499bd4fee56951d7cfa1347f")
_ORDERS = "current_r3_orders.jsonl.gz"
_PROVENANCE = "current_r3_provenance.json"
_REPORT = "current_r3.json"
_CLEAN_ORDERS = "current_r3_clean_da_orders.jsonl.gz"
_CLEAN_PROVENANCE = "current_r3_clean_da_provenance.json"
_CLEAN_REPORT = "current_r3_clean_da.json"
_LABEL = "Retrospective source-default replay. The selector settings were informed by overlapping Round 3 dates."


def _selector_commit(value: str) -> str:
    for commit in _SELECTOR_PINS:
        if value in (commit, commit[:7]):
            return commit
    aliases = ", ".join(commit[:7] for commit in _SELECTOR_PINS)
    raise argparse.ArgumentTypeError(f"Choose a verified selector commit from {aliases}.")


def _quantity_signature(book: list[dict]) -> Counter:
    totals = Counter()
    for order in book:
        key = (pd.to_datetime(order["delivery_utc"], utc=True), order["side"])
        totals[key] += int(round(1000 * float(order["volume_mw"])))
    return totals


def _quantity_parity(native: dict, shifted: dict, shadow: dict) -> dict:
    audit = {}
    for day, original in native.items():
        proposed = shifted[day]
        base, clean = _quantity_signature(original), _quantity_signature(proposed)
        diffs = [{"product": product.isoformat(), "side": side,
                  "native_mw": base[product, side] / 1000, "clean_da_mw": clean[product, side] / 1000}
                 for product, side in sorted(base.keys() | clean.keys()) if base[product, side] != clean[product, side]]
        audit[day] = {
            "native_book_parity": recenter._signature(shadow[day]) == recenter._signature(original),
            "book_changes": recenter._signature(original) != recenter._signature(proposed),
            "same_order_count": len(original) == len(proposed),
            "ordered_product_sides": len(base.keys() | clean.keys()),
            "quantity_differences": diffs,
        }
    return audit


def _capture_in_snapshot(panel: Path, official: Path, feeds: Path, archive: Path, repo: Path, outdir: Path,
                         *, selector_commit: str, clean_da: bool = False) -> None:
    columns = ["da", "settlement", "gate_utc"]
    if clean_da:
        columns.append("da_hat")
    frame = pd.read_parquet(panel, columns=columns)
    grid = pd.date_range(pd.Timestamp(START, tz="UTC"), periods=len(frame), freq="h", unit=frame.index.unit)
    if frame.empty or len(frame) % 24 or not frame.index.equals(grid):
        raise ValueError("The current selector requires the contiguous original opening history to rebuild its state.")
    source_modules = transfer._source_modules
    wind_audit = {}
    clean_centers = frame["da_hat"].to_dict() if clean_da else {}
    native_ladders, shifted_ladders = {}, {}
    shadow_books, alternate_books, gate_paths, night_jump_by_gate = {}, {}, {}, {}
    with TemporaryDirectory(prefix="sf-r3-state-") as name:
        blank_wind_cache = Path(name) / "wind_h23.json"

        def use_current_selector(path):
            modules, digests = source_modules(path)
            selector = modules["strategy"]
            if not selector._sat_weak_buy_supported or not selector.SATURDAY_WEAK_BUY_NO_EXTRA:
                raise ValueError("The current selector did not load its pinned Saturday weak-buy dependency.")
            native_wind_jump = selector.wind_jump_z

            def wind_jump(brief, store=False):
                # The isolated live writer is disabled. Persist only this replay's opening outlooks.
                value = native_wind_jump(brief, path=blank_wind_cache, store=True)
                wind_audit[str(brief["delivery_day"])[:10]] = value
                return value

            selector.wind_jump_z = wind_jump
            if clean_da:
                native_beta_ladder = selector.beta_ladder
                native_decide = selector.decide
                ladder_product = modules["strategy_v2"].ladder_delivery

                def with_clean_center(s_hat, d_hat, cap_mw, n, lo, hi, fallback):
                    product = ladder_product.get()
                    center = clean_centers.get(product)
                    if center is None or not np.isfinite(center):
                        return native_beta_ladder(s_hat, d_hat, cap_mw, n, lo, hi, fallback)
                    # The selector has already applied its spread, drift, volume tilt and cap. This
                    # source call performs its own split, Saturday offsets, clipping and rounding.
                    native_ladders[product] = native_beta_ladder(s_hat, d_hat, cap_mw, n, lo, hi, fallback)
                    result = native_beta_ladder(s_hat, center, cap_mw, n, lo, hi, fallback)
                    shifted_ladders[product] = result
                    return result

                def decide_and_check(brief, spreads):
                    native_ladders.clear()
                    shifted_ladders.clear()
                    result = native_decide(brief, spreads)
                    products = brief["products"]
                    day = str(brief["delivery_day"])[:10]
                    # e2fc631 opens the night jump book only when its jump is present at the gate.
                    night_jump = bool(getattr(selector, "NIGHT_JUMP_MW_PER_Z", 0) and selector.NIGHT_OFF_UTC
                                      and selector.SIZE_BETA and wind_audit[day] is not None)
                    disabled_hours = frozenset() if night_jump else selector.NIGHT_OFF_UTC

                    def postfiltered(ladders):
                        book = [{"delivery_utc": product, "side": side, "price_eur_mwh": price, "volume_mw": volume}
                                for product in products for side, price, volume in ladders.get(product, ())]
                        return selector.drop_buys(selector.drop_hours(book, disabled_hours), selector.BUY_OFF_UTC)

                    shadow_books[day] = postfiltered(native_ladders)
                    alternate_books[day] = postfiltered(shifted_ladders)
                    gate_paths[day] = len(shifted_ladders)
                    night_jump_by_gate[day] = night_jump
                    return result

                selector.beta_ladder = with_clean_center
                selector.decide = decide_and_check
            return modules, digests

        # Transfer independently checks all loaded selector modules against this source and starts empty
        # drift/hour-bias stores. It feeds only matured prices and revisions available at each opening.
        with patch.object(transfer, "PINNED_ORIGIN", selector_commit), patch.object(transfer, "_source_modules", use_current_selector):
            _, books, provenance = transfer._production_forecasts(frame, official, feeds, archive, repo)
    opening_days = frame.index[::24].strftime("%Y-%m-%d").tolist()
    if list(wind_audit) != opening_days or [record["day"] for record in books] != opening_days:
        raise ValueError("The current selector did not process every chronological opening exactly once.")
    if wind_audit[opening_days[0]] is not None:
        raise ValueError("The initial gate unexpectedly had a cached previous wind outlook.")
    books_path = outdir / (_CLEAN_ORDERS if clean_da else _ORDERS)
    if clean_da:
        native_path = outdir / _ORDERS
        native_provenance = _read_json(outdir / _PROVENANCE)
        native_sha = _digest(native_path)
        if (native_provenance["orders_sha256"] != native_sha or
                native_provenance["selector_commit"] != selector_commit or
                native_provenance["panel_sha256"] != _digest(panel) or
                native_provenance["official_manifest_sha256"] != _digest(official / "manifest.json") or
                native_provenance["forecast_feeds_sha256"] != provenance["forecast_feeds_sha256"] or
                native_provenance["source_sha256"] != provenance["source_sha256"] or
                native_provenance["reconstructed_wind_jump_by_day"] != wind_audit):
            raise ValueError("The independently rebuilt clean-DA route does not share the native source and inputs.")
        native_books = recenter._index_order_tape(native_path)
        shifted_books = {record["day"]: record["orders"] for record in books}
        if list(native_books) != list(shifted_books):
            raise ValueError("The native and clean-DA selector books have different gate histories.")
        parity = _quantity_parity(native_books, shifted_books, shadow_books)
        for day, audit in parity.items():
            audit["direct_ladder_products"] = gate_paths[day]
            audit["night_jump_active"] = night_jump_by_gate[day]
            audit["clean_da_ladder_parity"] = recenter._signature(alternate_books[day]) == recenter._signature(shifted_books[day])
        provenance["native_orders_sha256"] = native_sha
        provenance["gate_parity"] = parity
    with gzip.open(books_path, "wt", encoding="utf-8", compresslevel=1) as dest:
        for record in books:
            dest.write(json.dumps(record, default=str, allow_nan=False) + "\n")
    provenance.update({
        "selector_commit": selector_commit,
        "comparison_scope": _LABEL,
        "clean_auction_center": clean_da,
        "state": "Empty drift, hour-bias and wind caches at the first original opening. Wind H23 rows are written "
                 "only to a temporary cache as each opening arrives. Runtime writer state is unverified.",
        "panel_sha256": _digest(panel),
        "official_manifest_sha256": _digest(official / "manifest.json"),
        "orders_sha256": _digest(books_path),
        "reconstructed_wind_jump_by_day": wind_audit,
    })
    _write_json(outdir / (_CLEAN_PROVENANCE if clean_da else _PROVENANCE), provenance)


def capture(panel: Path, official: Path, feeds: Path, archive: Path, repo: Path, outdir: Path, *,
            selector_commit: str = ORIGIN, clean_da: bool = False) -> None:
    selector_commit = _selector_commit(selector_commit)
    outdir.mkdir(parents=True, exist_ok=True)
    native_provenance = outdir / _PROVENANCE
    if native_provenance.is_file() and _read_json(native_provenance)["selector_commit"] != selector_commit:
        raise ValueError("The output directory already contains a different selector commit.")
    project = Path(__file__).resolve().parents[2]
    with TemporaryDirectory(prefix="sf-r3-source-") as name:
        snapshot = Path(name)
        bot_archive = subprocess.check_output([
            "git", "-C", str(repo), "archive", "--format=tar", "--prefix=bot/", f"{selector_commit}:bot",
        ])
        with tarfile.open(fileobj=BytesIO(bot_archive)) as files:
            files.extractall(snapshot, filter="data")
        env = {key: value for key, value in os.environ.items() if not key.startswith("SF_")}
        env["PYTHONPATH"] = os.pathsep.join(filter(None, (str(snapshot), str(project), env.get("PYTHONPATH"))))
        env["OPENBLAS_NUM_THREADS"] = "1"
        env["OMP_NUM_THREADS"] = "1"
        subprocess.run([
            sys.executable, "-P", "-m", "research.grid_model.current_r3", "--snapshot-worker", selector_commit,
            *(str(path.resolve()) for path in (panel, official, feeds, archive, repo, outdir)),
            *(("--clean-da",) if clean_da else ()),
        ], env=env, check=True)


class _ArchivedOrderPolicy:
    DEFAULTS = {"clean_da": False}

    def __init__(self, action_fields: list[str], clean_fields: list[str] | None, selector_commit: str) -> None:
        self.action_fields = action_fields
        self.clean_fields = clean_fields
        mode = "retrospective" if clean_fields is None else "clean_da"
        self.name = f"grid_current_r3_{selector_commit[:7]}_{mode}"

    def fit_predict(self, split, params):
        fields = self.clean_fields if params["clean_da"] else self.action_fields
        return split.test_df[fields].to_numpy(dtype=float).reshape(len(split.test_df), -1, 3)


class _ArchivedLadderReplay(_LadderReplay):
    def load_split(self, zone):
        split = super().load_split(zone)
        fields = [name for name in split.test_df if name.startswith("order_")]
        return replace(split, feature_cols=[*split.feature_cols, *fields])


def _actions(test: pd.DataFrame, books: dict, *, prefix: str = "order_native") -> tuple[pd.DataFrame, list[str]]:
    width = max(1, int(test[trading._COUNT].max()))
    values = np.zeros((len(test), width, 3))
    for i, (day, daily) in enumerate(test.groupby(test.index.normalize(), sort=False)):
        key = day.strftime("%Y-%m-%d")
        # Validate the real source's books rather than approximating the shape, jump or Saturday ladders.
        if key not in books:
            raise ValueError(f"The later selector emitted no identifiable book for {key}.")
        orders = _validate_orders(books[key], trading._gate_brief(daily), daily.index)
        counts = np.zeros(24, dtype=int)
        for order in orders:
            hour = pd.Timestamp(order["delivery_utc"]).hour
            if counts[hour] >= width:
                raise ValueError(f"Unexpected orders on both sides of the same product on {key}.")
            values[24 * i + hour, counts[hour]] = (1 if order["side"] == "buy" else -1,
                                                  order["price_eur_mwh"], order["volume_mw"])
            counts[hour] += 1
    fields = [f"{prefix}_{slot}_{name}" for slot in range(width) for name in ("side", "price", "volume")]
    return pd.DataFrame(values.reshape(len(test), -1), columns=fields, index=test.index), fields


def _scored_parity(periods: list[str], provenance: dict) -> dict:
    gates = {day: provenance["gate_parity"][day] for day in periods}
    failures = {day: audit for day, audit in gates.items()
                if not audit["native_book_parity"] or not audit["clean_da_ladder_parity"] or
                audit["direct_ladder_products"] != 24 or audit["quantity_differences"]}
    if failures:
        raise ValueError(f"The DA substitution did not preserve the native gate path or exact side quantities: {failures}")
    quantity_groups = len(gates) * 24 * 2
    ordered_groups = sum(audit["ordered_product_sides"] for audit in gates.values())
    return {
        "scored_gates": len(gates),
        "native_shadow_matches_recorded_gate_count": sum(audit["native_book_parity"] for audit in gates.values()),
        "clean_da_matches_direct_ladder_gate_count": sum(audit["clean_da_ladder_parity"] for audit in gates.values()),
        "gates_with_price_changes": sum(audit["book_changes"] for audit in gates.values()),
        "gates_with_unchanged_order_count": sum(audit["same_order_count"] for audit in gates.values()),
        "product_side_quantity_groups": quantity_groups,
        "ordered_product_side_quantity_groups": ordered_groups,
        "unchanged_quantity_groups": quantity_groups,
        "unchanged_quantity_fraction": 1.0,
        "quantity_comparison_unit_mw": 0.001,
        "gate_audits": gates,
    }


def score(panel: Path, official: Path, feeds: Path, fixed_report: Path, runs_dir: Path, outdir: Path,
          *, selector_commit: str = ORIGIN, clean_da: bool = False) -> dict:
    selector_commit = _selector_commit(selector_commit)
    fixed = _read_json(fixed_report)
    orders_path = outdir / (_CLEAN_ORDERS if clean_da else _ORDERS)
    provenance = _read_json(outdir / (_CLEAN_PROVENANCE if clean_da else _PROVENANCE))
    sources = {"panel_sha256": panel, "official_manifest_sha256": official / "manifest.json", "orders_sha256": orders_path}
    if (provenance["selector_commit"] != selector_commit or bool(provenance.get("clean_auction_center")) != clean_da or
            any(_digest(path) != provenance[key] for key, path in sources.items())):
        raise ValueError("The current order tape does not match the verified capture inputs.")
    if fixed["pinned_origin"] != transfer.PINNED_ORIGIN:
        raise ValueError("The fixed comparison did not use the original pinned reference.")
    selection = fixed["gate_example"]["arm"]
    receipt = load_summary(fixed["actual_receipts"]["run_id"], runs_dir=runs_dir)
    periods = receipt["period_ids"]
    native_report = None
    parity = None
    if clean_da:
        native_report = _read_json(outdir / _REPORT)
        if (native_report["current_orders_sha256"] != provenance["native_orders_sha256"] or
                native_report["current_orders_sha256"] != _digest(outdir / _ORDERS) or
                native_report["selector_commit"] != selector_commit or
                native_report["fixed_report_sha256"] != _digest(fixed_report)):
            raise ValueError("The evaluated current selector and the native book audit have different sources.")
        parity = _scored_parity(periods, provenance)
    dates = pd.DatetimeIndex(pd.to_datetime(periods, utc=True))
    phase = receipt["problem"].removeprefix("grid_trading_")
    columns = [*trading._FEATURES[:-1], "da", "settlement", "team_mwh"]
    frame = pd.read_parquet(panel, columns=columns)
    window = fixed["window"]
    first, last = pd.Timestamp(window["start_utc"]), pd.Timestamp(window["stop_utc_exclusive"])
    frame = frame.loc[(frame.index >= first) & (frame.index < last)]
    test, replays, _ = trading._prepare_cached(frame, official, feeds, outdir)
    common = {day: replays[day] for day in dates}
    test = test.loc[test.index.normalize().isin(dates)]
    actions, fields = _actions(test, recenter._index_order_tape(outdir / _ORDERS))
    test = test.join(actions)
    clean_fields = None
    if clean_da:
        alternative, clean_fields = _actions(test, recenter._index_order_tape(orders_path), prefix="order_clean_da")
        test = test.join(alternative)
    train = test.iloc[:0]
    cache = {}
    scenarios = {}
    windows = fixed.get("comparison_windows", {})
    policy = _ArchivedOrderPolicy(fields, clean_fields, selector_commit)
    for k, arms in fixed["scenarios"].items():
        impact = float(k)
        problem = _ArchivedLadderReplay(train, test, common, phase, impact, False, cache, False)
        references = {"actual_receipts": receipt["run_id"]}
        if native_report is None:
            references["pinned_production"] = arms["pinned_production"]["actual_receipts"]["run_id"]
            references["selected_fixed_arm"] = arms[selection]["actual_receipts"]["run_id"]
        else:
            references["current_native"] = native_report["scenarios"][k]["actual_receipts"]["run_id"]
        comparisons, same_scores = {}, None
        for label, run_id in references.items():
            baseline = load_summary(run_id, runs_dir=runs_dir)
            if label != "actual_receipts" and baseline["extra_metrics"]["incremental_rt_impact_eur_mwh_per_mw"] != impact:
                raise ValueError(f"Fixed reference {run_id} differs from the {impact:g} impact scenario.")
            result, _ = run_evaluation(
                problem, policy, params={"clean_da": clean_da}, zone="dev", runs_dir=runs_dir,
                baseline_run_id=run_id, check_causality=True,
                note=f"grid-current-r3-{selector_commit[:7]}-{'clean-da' if clean_da else 'retrospective'}:"
                     f"vs-{label}:incremental-rt-K={impact:g}",
            )
            _paired(result, periods, runs_dir)
            if same_scores is not None and same_scores != result.period_scores:
                raise ValueError("The current selector's daily economic tape changed across paired reference arms.")
            same_scores = result.period_scores
            evidence = _pnl_evidence(result, baseline)
            gains = pd.Series(evidence["daily_delta_eur"])
            days = pd.to_datetime(gains.index, utc=True)
            evidence["by_window"] = {}
            for name, boundaries in windows.items():
                start = pd.Timestamp(boundaries["start_utc"])
                stop = pd.Timestamp(boundaries["stop_utc_exclusive"])
                evidence["by_window"][name] = _window_stats(gains.loc[(days >= start) & (days < stop)])
            comparisons[label] = evidence
        scenarios[k] = comparisons
    report = {
        "selector_commit": selector_commit,
        "selector_name": provenance["name"],
        "comparison_scope": _LABEL,
        "state": provenance["state"],
        "selected_fixed_arm": selection,
        "fixed_report_sha256": _digest(fixed_report),
        "current_orders_sha256": provenance["orders_sha256"],
        "window": window,
        "comparison_windows": windows,
        "coverage": fixed["coverage"],
        "current_fallback_days": [day for day in provenance["unaligned_or_fallback_days"] if day in periods],
        "current_wind_jump_off_days": [day for day in periods if provenance["reconstructed_wind_jump_by_day"][day] is None],
        "scenarios": scenarios,
    }
    if clean_da:
        report.update({
            "auction_center": "Gate-censored clean DA is passed to the unchanged current beta ladder after spread tilt.",
            "native_orders_sha256": provenance["native_orders_sha256"],
            "gate_order_parity": parity,
        })
    _write_json(outdir / (_CLEAN_REPORT if clean_da else _REPORT), report)
    return report


def main() -> None:
    if len(sys.argv) in (9, 10) and sys.argv[1] == "--snapshot-worker":
        _capture_in_snapshot(*map(Path, sys.argv[3:9]), selector_commit=_selector_commit(sys.argv[2]),
                             clean_da=len(sys.argv) == 10 and sys.argv[9] == "--clean-da")
        return
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="stage", required=True)
    capture_parser = commands.add_parser("capture", help="Replay the pinned current selector from the original openings.")
    score_parser = commands.add_parser("score", help="Pair its emitted order books against evaluated reference arms.")
    for stage, specific in ((capture_parser, ("archive", "repo")), (score_parser, ("fixed-report", "runs-dir"))):
        for flag in ("panel", "official", "feeds", "outdir", *specific):
            stage.add_argument(f"--{flag}", type=Path, required=True)
        stage.add_argument("--selector-commit", type=_selector_commit, default=ORIGIN,
                           help="Verified selector source pin, 9b3d97f or e2fc631.")
        stage.add_argument("--clean-da", action="store_true", help="Replace only the auction center with the clean gate forecast.")
    args = parser.parse_args()
    if args.stage == "capture":
        capture(args.panel, args.official, args.feeds, args.archive, args.repo, args.outdir,
                selector_commit=args.selector_commit, clean_da=args.clean_da)
    else:
        score(args.panel, args.official, args.feeds, args.fixed_report, args.runs_dir, args.outdir,
              selector_commit=args.selector_commit, clean_da=args.clean_da)


if __name__ == "__main__":
    main()
