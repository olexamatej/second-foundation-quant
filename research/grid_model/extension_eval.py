"""Evaluate the preselected absolute-settlement hybrid, or quote an offline gate."""

from __future__ import annotations

import argparse
from collections import Counter
import gzip
import json
from pathlib import Path

import numpy as np
import pandas as pd

from research.grid_model import panel, predict, recenter, trading
from research.grid_model.component_evals import _evidence, _validate_hours
from research.grid_model.spread_transfer import _inputs as _original_inputs
from research.grid_model.study import _digest, _read_json, _with_predictions, _write_json
from research.grid_model.transfer import (
    PINNED_ORIGIN, _PRODUCTION_FORECAST, _TransferForecast, _TransferProblem, _production_forecasts,
)
from sf_harness.evaluator import run_evaluation
from sf_harness.store import load_summary
from sf_harness.strategies.grid_fit import TARGET_HATS
from sf_harness.strategies.grid_portfolio import forecast_gate


_START = pd.Timestamp("2026-08-28", tz="UTC")
_STOP = pd.Timestamp("2026-12-13", tz="UTC")
_PHASE = "extension"
_PICK_K = "0.02"
_PAIRED = {"paired_error_book": True}


def _series(name, rows):
    return rows[name].to_numpy(dtype=float)


def _risk(summary):
    pnl = np.asarray(summary.period_scores, dtype=float)
    equity = np.r_[0.0, pnl.cumsum()]
    sample_sd = pnl.std(ddof=1) if len(pnl) > 1 else 0.0
    return {
        "annualized_daily_pnl_sharpe": float(np.sqrt(365) * pnl.mean() / sample_sd) if sample_sd > 0 else None,
        "max_drawdown_eur": float(np.max(np.maximum.accumulate(equity) - equity)),
    }


def _pnl_evidence(summary, baseline=None):
    return {**trading._summary(summary, baseline), **_risk(summary)}


def _phase_caps(predictors, replays):
    columns = ["buy_cap", "sell_cap", trading._COUNT]
    later = predictors.loc[_START:, columns]
    by_day = later.groupby(later.index.normalize(), sort=False)
    if by_day.nunique().gt(1).any(axis=None):
        raise ValueError("Cannot summarize a cap regime without its within-day product constraints.")
    limits = by_day.first()
    dates = pd.Index(limits.index.strftime("%Y-%m-%d"))
    codes = {str(day.date()): f"{buy:g}/{sell:g} MW, {count:g} orders per side"
             for day, buy, sell, count in limits.itertuples()}
    required = dict(Counter(codes[key] for key in dates))
    paired = dict(Counter(codes[str(day.date())] for day in replays if day >= _START))
    return codes, {key: {"requested_days": count, "paired_days": paired.get(key, 0)}
                   for key, count in required.items()}


def _by_cap(summary, base, caps):
    days = pd.Index(summary.period_ids)
    gain = pd.Series(np.asarray(summary.period_scores) - base.period_scores, index=days)
    groups = pd.Index([caps[day] for day in days])
    return {
        label: {"days": int(len(series)), "total_delta_eur": float(series.sum()), "delta_eur_day": float(series.mean())}
        for label, series in gain.groupby(groups, sort=False)
    }


def _component_scores(clean, producer, runs_dir):
    prior = clean.index < _START
    results = {}
    for target in TARGET_HATS:
        has_producer = target in producer and np.isfinite(_series(target, producer.loc[~prior])).all()
        with_producer = clean.assign(**{_PRODUCTION_FORECAST: producer[target] if has_producer else np.nan})
        problem = _TransferProblem(with_producer.loc[prior], with_producer.loc[~prior], target, 0.05)
        problem.name = f"grid_component_{target}_extension"
        strategy = _TransferForecast(f"grid_extension_{target}")
        options = {"runs_dir": runs_dir, "check_causality": True}
        reference, _ = run_evaluation(problem, strategy, note="grid-extension:clean-component", **options)
        scored = {"clean": _evidence(reference)}
        if has_producer:
            result, _ = run_evaluation(
                problem, strategy, params={"production_slot": True}, baseline_run_id=reference.run_id,
                note="grid-extension:pinned-component", **options,
            )
            scored["pinned"] = _evidence(result)
        scored["hybrid"] = scored["pinned"] if target == "settlement" else scored["clean"]
        results[target] = scored
    return results


def _admit_pinned(predictors, producer, orders, replays):
    """Verify the independently reconstructed pinned ladder against the actual selector output."""
    expected = {record["day"]: record["orders"] for record in orders}
    if len(expected) != len(orders):
        raise ValueError("Duplicate synthetic producer order books.")
    renamed = producer[["da", "spread_hat", "ladder_cap_mw"]].rename(
        columns={"da": "incumbent_da_center", "spread_hat": "incumbent_spread_center"},
    )
    pinned = predictors.drop(columns=[trading._TIME]).join(renamed)
    pinned[recenter._TIME] = pinned.index
    source = ["incumbent_da_center", "incumbent_spread_center", "ladder_cap_mw", trading._COUNT]
    audit, common = [], {}
    for day, rows in pinned.groupby(pinned.index.normalize(), sort=False):
        key = str(day.date())
        if key not in expected:
            reason = "missing exact pinned selector book"
        elif not np.isfinite(rows[source].to_numpy(dtype=float)).all():
            reason = "incomplete pinned ladder inputs"
        else:
            signature = recenter._signature([order for row in rows.itertuples() for order in recenter._pinned_hour(row, 0.0)])
            if signature != recenter._signature(expected[key]):
                reason = "independent reconstruction disagrees with pinned selector book"
            else:
                reason = None
        audit.append({"day": key, "pinned_book_parity": reason is None, "reason": reason})
        if reason is None and day in replays:
            common[day] = replays[day]
    return pinned, common, audit


def _historical_parity(clean, producer, orders, old, study_dir, predictors, replays, runs_dir):
    prior_producer = pd.read_parquet(study_dir / "production_forecasts.parquet")
    if not prior_producer.index.equals(old.index) or not prior_producer.columns.equals(producer.columns):
        raise ValueError("Prior pinned selector forecasts have a different schema or delivery grid.")
    clean_cols = list(TARGET_HATS.values())
    np.testing.assert_allclose(clean.loc[old.index, clean_cols], old[clean_cols], rtol=1e-10, atol=1e-7,
                               err_msg="Original frozen clean forecast prefix")
    np.testing.assert_allclose(producer.loc[old.index], prior_producer, rtol=1e-10, atol=1e-7,
                               err_msg="Original reconstructed producer forecast prefix")
    original_orders = recenter._index_order_tape(study_dir / "production_orders.jsonl.gz")
    current = {entry["day"]: entry["orders"] for entry in orders}
    if any(day not in current or recenter._signature(book) != recenter._signature(current[day])
           for day, book in original_orders.items()):
        raise ValueError("Pinned producer changes an original historical selector book.")
    old_frozen = _read_json(study_dir / "frozen.json")
    old_transfer = _read_json(study_dir / "production_transfer.json")
    ref_id = old_transfer["compared_slots"]["settlement"]["trading"][_PICK_K]["run_id"]
    reference = load_summary(ref_id, runs_dir=runs_dir)
    old_cutoff = pd.Timestamp(old_frozen["provenance"]["selection_stop_utc_exclusive"])
    original = predictors.loc[old.index].copy()
    original["da_hat"] = old["da_hat"]
    original["settlement_hat"] = prior_producer["settlement"]
    regenerated = predictors.loc[old.index].copy()
    regenerated["settlement_hat"] = producer.loc[old.index, "settlement"]
    policy = trading.FrozenTradingPolicy("grid_extension_verify_original_hybrid")
    cache = {}
    def problem(frame):
        return trading._TradingProblem(frame.loc[frame.index < old_cutoff], frame.loc[frame.index >= old_cutoff],
                                       replays, "confirmation", float(_PICK_K), False, cache, True)

    original_problem = problem(original)
    original_split = original_problem.load_split("dev")
    original_actions = policy.fit_predict(original_split, _PAIRED)
    replay = problem(regenerated)
    replay_split = replay.load_split("dev")
    actions = policy.fit_predict(replay_split, _PAIRED)
    np.testing.assert_allclose(actions, original_actions, rtol=1e-10, atol=1e-7, err_msg="Original hybrid orders")
    result = replay.score(replay_split, actions)
    if result.period_ids != reference["period_ids"] or result.data_fingerprint != reference["data_fingerprint"]:
        raise ValueError("Original scored hybrid days differ from their canonical replay.")
    np.testing.assert_allclose(result.period_scores, reference["period_scores"], rtol=1e-10, atol=1e-6,
                               err_msg="Original canonical hybrid daily PnL")
    return {
        "prefix_clean_forecasts": "match",
        "prefix_pinned_forecasts": "match",
        "prefix_pinned_order_books": "match",
        "confirmation_hybrid_order_and_pnl_replay": "match",
        "reference_run_id": ref_id,
        "reference_impact": float(_PICK_K),
    }


def _portfolio_scores(predictors, producer, pinned, common, caps, runs_dir):
    old = predictors.index < _START
    clean_train, clean_test = predictors.loc[old], predictors.loc[~old]
    hybrid = predictors.assign(settlement_hat=producer["settlement"])
    hybrid_train, hybrid_test = hybrid.loc[old], hybrid.loc[~old]
    pinned_test = pinned.loc[~old & pinned.index.normalize().isin(common)]
    cache = {}
    reference, _ = run_evaluation(
        trading._TradingProblem(clean_train, clean_test, common, _PHASE, 0.0, True, cache, True),
        trading._ReceiptReference(), runs_dir=runs_dir, note="grid-extension:actual-receipts",
    )
    scenarios = {}
    for impact in trading._SCENARIOS:
        suffix = f"{impact:g}"
        options = dict(runs_dir=runs_dir, check_causality=True)
        pinned_problem = recenter._PinnedRerunProblem(pinned_test, common, impact, cache)
        pinned_problem.name = f"grid_trading_{_PHASE}"
        pinned_policy = recenter.RecenteredBook()
        pinned_policy.name = f"grid_extension_pinned_selector_{suffix}"
        producer_reference, _ = run_evaluation(
            pinned_problem, pinned_policy,
            baseline_run_id=reference.run_id, note=f"grid-extension:pinned-producer:K={suffix}", **options,
        )
        clean_reference, _ = run_evaluation(
            trading._TradingProblem(clean_train, clean_test, common, _PHASE, impact, False, cache, True),
            trading.FrozenTradingPolicy(f"grid_extension_all_clean_{suffix}"), params=_PAIRED,
            baseline_run_id=reference.run_id, note=f"grid-extension:unchanged-clean:K={suffix}", **options,
        )
        candidate = trading._TradingProblem(hybrid_train, hybrid_test, common, _PHASE, impact, False, cache, True)
        policy = trading.FrozenTradingPolicy(f"grid_extension_absolute_settlement_{suffix}")
        comparisons, observed = {}, None
        for label, baseline in (
            ("actual_receipts", reference), ("pinned_selector", producer_reference), ("all_clean", clean_reference),
        ):
            result, _ = run_evaluation(
                candidate, policy, params=_PAIRED, baseline_run_id=baseline.run_id,
                note=f"grid-extension:absolute-settlement-vs-{label}:K={suffix}", **options,
            )
            if observed is None:
                observed = result.period_scores
            elif result.period_scores != observed:
                raise ValueError("Hybrid scores changed across alternative baselines.")
            comparisons[label] = {**_pnl_evidence(result, baseline), "by_actual_cap": _by_cap(result, baseline, caps)}
        scenarios[str(impact)] = {
            "pinned_vs_receipts": _pnl_evidence(producer_reference, reference),
            "clean_vs_receipts": _pnl_evidence(clean_reference, reference),
            "hybrid": comparisons,
        }
    return {"actual_receipts": _pnl_evidence(reference), "scenarios": scenarios}


def evaluate_extension(study_dir: Path, official: Path, feeds: Path, archive: Path, pinned_repo: Path, outdir: Path):
    from research.grid_model.extension_capture import load_panel

    if study_dir.resolve() == outdir.resolve():
        raise ValueError("Write the extension into a directory separate from the frozen study.")
    original, _, frozen, _ = _original_inputs(study_dir)
    runs_dir = Path(frozen["provenance"]["runs_dir"])
    raw = load_panel(official, feeds)
    expected = pd.date_range(pd.Timestamp(panel.START, tz="UTC"), _STOP, inclusive="left", freq="h")
    # Parquet and date_range may represent the same UTC instants at
    # different resolutions. Keep all 12,000 timestamps in the comparison.
    observed = raw.index.as_unit("ns")
    prefix = observed[observed < _START]
    if not observed.equals(expected.as_unit("ns")) or not prefix.equals(original.index.as_unit("ns")):
        raise ValueError(f"Expected the continuous 500-day UTC grid; observed {len(observed)} rows "
                         f"from {observed.min()} through {observed.max()}, with {len(prefix)} prefix rows.")
    raw.index = raw.index.as_unit(original.index.unit)
    _validate_hours(raw)
    if trading._SCENARIOS != (0.0, 0.0087, 0.02, 0.028):
        raise ValueError("Expected the frozen four settlement-impact scenarios.")
    clean = _with_predictions(raw, frozen["groups"])
    producer, orders, provenance = _production_forecasts(clean, official, feeds, archive, pinned_repo)
    if not np.isfinite(_series("settlement", producer)).all():
        raise ValueError("The preselected absolute-settlement hybrid requires a complete causal forecast tape.")
    outdir.mkdir(parents=True, exist_ok=True)
    clean_path = outdir / "clean_predictions.parquet"
    producer_path = outdir / "absolute_production_forecasts.parquet"
    orders_path = outdir / "pinned_orders.jsonl.gz"
    raw_path = outdir / "panel.parquet"
    raw.to_parquet(raw_path)
    clean.to_parquet(clean_path)
    producer.to_parquet(producer_path)
    with gzip.open(orders_path, "wt", encoding="utf-8", compresslevel=1) as dest:
        for entry in orders:
            dest.write(json.dumps(entry, default=str, allow_nan=False) + "\n")

    predictors, replays, actual_audit = trading._prepare_cached(clean, official, feeds, outdir)
    pinned, common, pinned_audit = _admit_pinned(predictors, producer, orders, replays)
    audit = pd.DataFrame(actual_audit).merge(pd.DataFrame(pinned_audit).rename(columns={"reason": "pinned_reason"}),
                                            on="day", validate="one_to_one")
    audit.to_csv(outdir / "extension_audit.csv", index=False)
    cap_codes, cap_coverage = _phase_caps(predictors, common)
    if not any(day >= _START for day in common):
        raise ValueError("There are no whole-day checks passing both receipt and pinned-book parity.")
    historical = _historical_parity(clean, producer, orders, original, study_dir, predictors, replays, runs_dir)
    report = {
        "recipe": "Frozen clean DA; reconstructed pinned absolute settlement; unchanged conditional execution.",
        "primary_comparisons": ["actual_receipts", "pinned_selector"],
        "secondary_comparison": "all_clean",
        "pinned_origin": PINNED_ORIGIN,
        "reconstructed_producer_provenance": provenance,
        "window": {"start_utc": _START.isoformat(), "stop_utc_exclusive": _STOP.isoformat()},
        "frozen_config_sha256": _digest(study_dir / "frozen.json"),
        "source_manifest_sha256": _digest(official / "manifest.json"),
        "clean_predictions_sha256": _digest(clean_path),
        "absolute_production_forecasts_sha256": _digest(producer_path),
        "pinned_orders_sha256": _digest(orders_path),
        "panel_sha256": _digest(raw_path),
        "historical_reproduction": historical,
        "coverage": {
            "extension_requested_days": int((_STOP - _START).days),
            "extension_actual_receipt_parity_days": sum(day >= _START for day in replays),
            "extension_pinned_book_parity_days": sum(row["pinned_book_parity"] and row["day"] >= str(_START.date())
                                                     for row in pinned_audit),
            "extension_joint_paired_days": sum(day >= _START for day in common),
            "actual_cap_and_order_limits": cap_coverage,
        },
        "risk_definition": "Mean daily EUR PnL over sample standard deviation times sqrt(365). "
                           "Max drawdown uses cumulative EUR PnL from zero.",
        "components": _component_scores(clean, producer, runs_dir),
    }
    _write_json(outdir / "extension.json", report)
    report["portfolio"] = _portfolio_scores(predictors, producer, pinned, common, cap_codes, runs_dir)
    _write_json(outdir / "extension.json", report)
    return report


def hybrid_gate(
    history: pd.DataFrame, opening: pd.DataFrame, frozen_groups: dict[str, list[str]],
    absolute_settlement: pd.Series, *, max_orders_per_side_per_product: int = 1,
) -> tuple[list[dict], pd.DataFrame, dict]:
    """Quote from absolute production settlement forecasts for matured history and the opening."""
    index = absolute_settlement.index
    if not isinstance(index, pd.DatetimeIndex) or str(index.tz) != "UTC" or not index.is_unique:
        raise ValueError("Expected one absolute settlement forecast per UTC product.")
    orders, forecasts, attribution = forecast_gate(
        history, opening, frozen_groups, overrides={"settlement": absolute_settlement},
    )
    return orders if max_orders_per_side_per_product > 0 else [], forecasts, attribution


def _gate(args):
    frozen = _read_json(args.frozen)
    payload = predict._read_json(args.brief)
    brief = payload.get("brief", payload)
    opening = predict._gate_frame(brief)
    gate_start = opening["gate_utc"].iat[0].normalize().to_pydatetime()
    history = pd.read_parquet(args.panel, filters=[("delivery_utc", "<", gate_start)])
    history = history.drop(columns=list(TARGET_HATS.values()), errors="ignore")
    # Reuse the existing original-brief loader for raw fuel, outage and mature curves.
    args.replay_day = None
    opening = predict._add_opening_feeds(opening, history, args)
    settlement = pd.read_parquet(args.absolute_settlement, columns=["settlement"])["settlement"]
    count = brief["order_constraints"].get("max_orders_per_side_per_product", 1)
    if count is None:
        count = 1
        brief = {**brief, "order_constraints": {**brief["order_constraints"], "max_orders_per_side_per_product": count}}
    orders, forecasts, attribution = hybrid_gate(history, opening, frozen["groups"], settlement,
                                                  max_orders_per_side_per_product=count)
    orders = predict._validate_orders(orders, brief, opening.index)
    output = {
        "delivery_day": brief["delivery_day"],
        "orders": orders,
        "forecasts": predict._records(forecasts),
        "attribution": {target: predict._records(parts) for target, parts in attribution.items()},
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    _write_json(args.output, output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    evaluate = sub.add_parser("eval", help="Score the frozen hybrid on the additional untouched delivery days")
    for option in ("study-dir", "official", "feeds", "archive", "pinned-repo", "outdir"):
        evaluate.add_argument(f"--{option}", type=Path, required=True)
    gate = sub.add_parser("gate", help="Write an offline hybrid book for a supplied original-style opening")
    for option in ("frozen", "panel", "feeds", "brief", "absolute-settlement", "output"):
        gate.add_argument(f"--{option}", type=Path, required=True)
    gate.add_argument("--quotes", type=Path, help="Gate-date commodity snapshot")
    gate.add_argument("--notices", type=Path, help="Gate-date outage snapshot")
    args = parser.parse_args()
    if args.mode == "eval":
        evaluate_extension(args.study_dir, args.official, args.feeds, args.archive, args.pinned_repo, args.outdir)
    else:
        _gate(args)


if __name__ == "__main__":
    main()
