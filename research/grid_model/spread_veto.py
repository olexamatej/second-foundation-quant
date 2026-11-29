"""Replay the native Round 3 book with a veto from the clean forecast spread sign."""

from __future__ import annotations

import argparse
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

from research.grid_model import recenter, trading
from research.grid_model.current_r3 import _ArchivedLadderReplay, _actions
from research.grid_model.execution import reclear_hour
from research.grid_model.extension_eval import _pnl_evidence
from research.grid_model.predict import _validate_orders
from research.grid_model.study import _digest, _read_json, _write_json
from research.grid_model.upgrade_execution import _paired, _window_stats
from sf_harness.core import EvaluationOutput, compute_data_fingerprint
from sf_harness.evaluator import run_evaluation
from sf_harness.strategies.grid_fit import TARGET_HATS


_ORIGIN = "e2fc631e4830f006499bd4fee56951d7cfa1347f"
_HATS = ("da_hat", "settlement_hat")
_FOSSIL = TARGET_HATS["fossil_cleared_mw"]


class _SpreadVeto:
    name = "grid_e2fc631_clean_spread_veto"
    DEFAULTS = {"spread_veto": False, "calibrated_spread": False, "fossil_shape": False}

    def __init__(self, fields: list[str], *, actual_books: bool = False) -> None:
        self.fields = fields
        if actual_books:
            self.name = "grid_actual_books_clean_spread_veto"

    def fit_predict(self, split, params) -> np.ndarray:
        gate = split.test_df
        book = gate[self.fields].to_numpy(dtype=float, copy=True).reshape(len(gate), -1, 3)
        if params["spread_veto"]:
            if params["calibrated_spread"]:
                from research.grid_model.spread_calibration import forecast

                history = pd.concat([split.train_df, gate])
                history = history.loc[history["gate_utc"].notna()]
                forecasts = forecast(history, include_fossil=params["fossil_shape"])
                clean_spread = pd.Series(forecasts, index=history.index).reindex(gate.index).to_numpy(dtype=float)
            else:
                clean_spread = (gate["settlement_hat"] - gate["da_hat"]).to_numpy(dtype=float)
            keep = book[:, :, 0] * np.sign(clean_spread)[:, None] > 0
            book[~keep] = 0
        return book


class _ForecastLadderReplay(_ArchivedLadderReplay):
    def load_split(self, zone):
        split = super().load_split(zone)
        if _FOSSIL in split.test_df:
            return replace(split, feature_cols=[*split.feature_cols, _FOSSIL])
        return split


class _ActualBookReplay(_ForecastLadderReplay):
    """Use released receipts for untouched products and re-clear changed products."""

    def score(self, split, predictions: np.ndarray) -> EvaluationOutput:
        if predictions.ndim != 3 or predictions.shape[0] != len(split.test_df) or predictions.shape[2] != 3:
            raise ValueError("Expected hourly actual-book plans with side, price and MW per order.")
        if not np.isfinite(predictions).all() or (predictions[:, :, 2] < 0).any():
            raise ValueError("Actual-book plans require finite prices and nonnegative quantities.")
        periods, hashes, market, traces = [], [], [], []
        hours = trading._HOURS
        changed_hours = 0
        for i, day in enumerate(split.test_df.index[::hours]):
            replay = self._replays.get(day)
            if replay is None:
                continue
            plans = predictions[i * hours:(i + 1) * hours]
            key = day, plans.tobytes()
            if key not in self._cache:
                da, filled = replay.da.copy(), replay.actual_mwh.copy()
                changed = np.zeros(hours, dtype=bool)
                for hour, (curve, original, plan) in enumerate(zip(replay.curves, replay.old_orders, plans, strict=True)):
                    wanted = [{"delivery_utc": day + pd.Timedelta(hours=hour),
                               "side": "buy" if side == 1 else "sell", "price_eur_mwh": float(price),
                               "volume_mw": float(volume)} for side, price, volume in plan if volume > 0]
                    if recenter._signature(wanted) == recenter._signature(original):
                        continue
                    changed[hour] = True
                    da[hour], filled[hour] = reclear_hour(curve, original, wanted)
                    if np.isclose(da[hour], replay.da[hour], atol=0.00005 + 1e-9, rtol=0):
                        da[hour] = replay.da[hour]
                self._cache[key] = da, filled, changed
            da, filled, changed = self._cache[key]
            settlement = replay.settlement - self._settlement_impact * (filled - replay.actual_mwh)
            pnl = replay.actual_pnl.copy()
            pnl[changed] = np.where(filled[changed] == 0, 0, filled[changed] * (settlement[changed] - da[changed]))
            if not np.isfinite(pnl).all():
                raise ValueError(f"Nonfinite actual-book PnL on {day.date()}.")
            changed_hours += int(changed.sum())
            periods.append(day.strftime("%Y-%m-%d"))
            hashes.append(replay.fingerprint)
            market.append(np.stack([replay.da, replay.settlement, replay.actual_mwh, replay.actual_pnl]))
            traces.append(np.stack([pnl, da, settlement, filled]))
        fingerprint = compute_data_fingerprint(self.name, split.zone, periods, np.asarray(market), {"curves_and_books": hashes})
        hourly = np.concatenate(traces, axis=1)
        return EvaluationOutput(
            self.metric_name, self.higher_is_better, periods, np.array([trace[0].sum() for trace in traces]), fingerprint,
            extra_metrics={"paired_hours": hourly.shape[1], "changed_book_hours": changed_hours,
                           "incremental_rt_impact_eur_mwh_per_mw": self._settlement_impact},
            timestamps=[f"{day}T{hour:02d}:00:00Z" for day in periods for hour in range(hours)],
            hourly_results=dict(zip(("pnl_eur", "da", "settlement", "filled_mwh"), hourly.tolist(), strict=True)),
        )


def _actual_orders(rows: pd.DataFrame, replay, official: Path) -> tuple[str, list[dict]]:
    day = rows.index[0].strftime("%Y-%m-%d")
    raw = trading._read(official / f"{day}.json.gz")
    round_id = str(raw["release"]["source_round_id"] or "")
    brief = raw["brief"]
    opening_id = brief.get("round_id") or brief.get("id")
    products = pd.DatetimeIndex(pd.to_datetime(brief["products"], utc=True)).as_unit(rows.index.unit)
    if not round_id or (opening_id is not None and str(opening_id) != round_id) or not products.equals(rows.index):
        raise ValueError("Submitted receipts do not match the original opening round and delivery grid.")
    fields = ("delivery_utc", "side", "price_eur_mwh", "volume_mw")
    orders = [{key: order[key] for key in fields} for hourly in replay.old_orders for order in hourly]
    _validate_orders(orders, trading._gate_brief(rows), rows.index)
    return round_id, orders


def _actual_actions(test: pd.DataFrame, source_books: dict) -> tuple[pd.DataFrame, list[str]]:
    hours = trading._HOURS
    width = 2 * max(1, int(test[trading._COUNT].max()))
    plan = np.zeros((len(test), width, 3))
    for i, (day, _) in enumerate(test.groupby(test.index.normalize(), sort=False)):
        used = np.zeros(hours, dtype=int)
        for order in source_books[str(day.date())]:
            hour = pd.to_datetime(order["delivery_utc"], utc=True).hour
            plan[i * hours + hour, used[hour]] = (1 if order["side"] == "buy" else -1,
                                                 order["price_eur_mwh"], order["volume_mw"])
            used[hour] += 1
    fields = [f"order_actual_{slot}_{name}" for slot in range(width) for name in ("side", "price", "volume")]
    return pd.DataFrame(plan.reshape(len(test), -1), columns=fields, index=test.index), fields


def _sources(panel: Path, orders: Path | None, official: Path) -> dict:
    sources = {"panel_sha256": _digest(panel), "official_manifest_sha256": _digest(official / "manifest.json")}
    if orders is None:
        return sources
    sources["orders_sha256"] = _digest(orders)
    path = orders.with_name("current_r3_provenance.json")
    if path.is_file():
        pinned = _read_json(path)
        if (pinned["selector_commit"] != _ORIGIN or pinned.get("clean_auction_center", False) or
                any(pinned[key] != value for key, value in sources.items())):
            raise ValueError("The supplied order tape and panel differ from the verified native e2fc631 capture.")
        sources["source_provenance_sha256"] = _digest(path)
    return sources


def _evidence(result, baseline) -> dict:
    evidence = _pnl_evidence(result, baseline)
    daily = pd.Series(evidence["daily_delta_eur"], dtype=float).sort_values(kind="stable")
    evidence["tail_sensitivity"] = {
        "drop_best_5": _window_stats(daily.iloc[:-5].sort_index()),
        "drop_worst_5": _window_stats(daily.iloc[5:].sort_index()),
        "drop_best_and_worst_5": _window_stats(daily.iloc[5:-5].sort_index()),
    }
    return evidence


def evaluate(panel: Path, orders: Path | None, official: Path, feeds: Path, runs: Path, out: Path,
             *, start: str, stop: str, calibrated: bool = False, fossil: bool = False,
             actual_books: bool = False) -> dict:
    first, end = pd.to_datetime([start, stop], utc=True)
    if first != first.normalize() or end != end.normalize() or first >= end:
        raise ValueError("Use UTC delivery dates with an exclusive stop after the start.")
    if actual_books == (orders is not None):
        raise ValueError("Choose either the actual books or the pinned selector order tape.")
    sources = _sources(panel, orders, official)
    out.mkdir(parents=True, exist_ok=True)
    calibrated = calibrated or fossil
    columns = [*trading._FEATURES[:-1], "da", "settlement", "team_mwh"]
    if fossil:
        columns.append(_FOSSIL)
    frame = pd.read_parquet(panel, columns=columns)
    if not isinstance(frame.index, pd.DatetimeIndex) or str(frame.index.tz) != "UTC" or not frame.index.is_unique:
        raise ValueError("The forecast panel must contain unique UTC delivery hours.")
    hours = pd.date_range(first, end, inclusive="left", freq="h", unit=frame.index.unit)
    missing_panel = set(hours.difference(frame.index).normalize())
    test, replays, receipts = trading._prepare_cached(frame.reindex(hours), official, feeds, out)
    if fossil:
        test[_FOSSIL] = frame[_FOSSIL].reindex(test.index)
    source_books = {} if actual_books else recenter._index_order_tape(orders)
    paired, audit = {}, []
    round_ids = set()
    limits = ["buy_cap", "sell_cap", "price_floor", "price_cap", trading._COUNT]
    for (day, rows), receipt in zip(test.groupby(test.index.normalize(), sort=False), receipts, strict=True):
        day_id = day.strftime("%Y-%m-%d")
        issues = []
        if day in missing_panel:
            issues.append("Incomplete UTC forecast panel.")
        if day not in replays:
            issues.append(receipt["reason"] or "Receipt and auction parity unavailable.")
        if not actual_books and day_id not in source_books:
            issues.append("Native order book unavailable.")
        if rows["gate_utc"].isna().any():
            issues.append("Missing gate timestamp.")
        if not np.isfinite(rows[list(_HATS)].to_numpy()).all():
            issues.append("Nonfinite gate auction or settlement forecast.")
        round_id = None
        if not issues:
            try:
                if not rows[limits].nunique(dropna=False).eq(1).all():
                    raise ValueError("Product limits are inconsistent across the opening.")
                if actual_books:
                    round_id, source_books[day_id] = _actual_orders(rows, replays[day], official)
                    if round_id in round_ids:
                        raise ValueError(f"Repeated archived round ID {round_id}.")
                    round_ids.add(round_id)
                else:
                    _validate_orders(source_books[day_id], trading._gate_brief(rows), rows.index)
            except (KeyError, OSError, TypeError, ValueError) as error:
                issues.append(f"Invalid native order book: {error}")
        day_audit = {"day": day_id, "receipt": receipt, "exclusion_reasons": issues}
        if actual_books:
            day_audit["round_id"] = round_id
        audit.append(day_audit)
        if not issues:
            paired[day] = replays[day]
    _write_json(out / "spread_veto_audit.json", {"days": audit})
    if not paired:
        raise ValueError("No dates passed native book, forecast and receipt parity checks.")
    admitted = test.loc[test.index.normalize().isin(paired)]
    recorder = _actual_actions if actual_books else _actions
    actions, fields = recorder(admitted, source_books)
    # Preserve unscored days in the causal calibration history. Their orders contribute zero to the replay.
    test = test if calibrated else admitted
    test = test.join(actions.reindex(test.index, fill_value=0))
    train = test.iloc[:0]
    if calibrated:
        train = frame.loc[frame.index < first].sort_index().copy()
        train[trading._TIME] = train.index
    periods = [day.strftime("%Y-%m-%d") for day in paired]
    source = "as_played" if actual_books else "pinned_selector"
    phase = f"spread_veto_{'as_played_' if actual_books else ''}{first:%Y%m%d}_{end:%Y%m%d}"
    options = {"zone": "dev", "runs_dir": runs, "check_causality": True}
    receipt, _ = run_evaluation(
        trading._TradingProblem(train, test, paired, phase, 0., True, {}, True),
        trading._ReceiptReference(), note="grid-spread-veto:actual-receipts", **options,
    )
    _paired(receipt, periods, runs)

    cache, scenarios = {}, {}
    policy = _SpreadVeto(fields, actual_books=actual_books)
    scorer = _ActualBookReplay if actual_books else _ForecastLadderReplay
    for impact in trading._SCENARIOS:
        problem = scorer(train, test, paired, phase, impact, False, cache, False)
        native, _ = run_evaluation(
            problem, policy, baseline_run_id=receipt.run_id,
            note=f"grid-spread-veto:native:incremental-rt-K={impact:g}", **options,
        )
        _paired(native, periods, runs)
        if actual_books and (native.period_scores != receipt.period_scores or not native.gate["identical"] or
                             native.extra_metrics["changed_book_hours"] != 0):
            raise ValueError("The unchanged actual book differs from the accepted receipts.")

        def compare(label, flags, baselines):
            results, previous = {}, None
            for name, baseline in baselines.items():
                candidate, _ = run_evaluation(
                    problem, policy, params=flags, baseline_run_id=baseline.run_id,
                    note=f"grid-spread-veto:{label}-vs-{name}:incremental-rt-K={impact:g}", **options,
                )
                _paired(candidate, periods, runs)
                if previous is not None and previous.period_scores != candidate.period_scores:
                    raise ValueError(f"{label} produced different daily results across paired baselines.")
                results[name] = _evidence(candidate, baseline)
                previous = candidate
            return previous, results

        raw_flags = {"spread_veto": True}
        raw, comparisons = compare("raw", raw_flags, {"native": native, "actual_receipts": receipt})
        scenario = {"native_vs_receipts": _evidence(native, receipt), "veto": comparisons}
        if calibrated:
            calibrated_flags = {**raw_flags, "calibrated_spread": True}
            fitted, scenario["calibrated"] = compare("calibrated", calibrated_flags, {"native": native, "veto": raw})
            if fossil:
                _, scenario["calibrated_fossil"] = compare(
                    "calibrated-fossil", {**calibrated_flags, "fossil_shape": True},
                    {"native": native, "calibrated": fitted},
                )
        scenarios[str(impact)] = scenario

    report = {
        "selector_commit": None if actual_books else _ORIGIN,
        "book_source": source,
        "mechanic": "Retain each native order at its existing price and MW only if its side agrees with the sign "
                    "of the gate settlement forecast minus the gate auction forecast. Zero spread abstains.",
        "sources": sources,
        "window": {"start_utc": first.isoformat(), "stop_utc_exclusive": end.isoformat()},
        "coverage": {"requested_days": len(audit), "paired_days": len(paired), "paired_hours": len(admitted),
                     "excluded_days": [day for day in audit if day["exclusion_reasons"]]},
        "actual_receipts": _pnl_evidence(receipt),
        "scenarios": scenarios,
    }
    _write_json(out / "spread_veto.json", report)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("panel", "official", "feeds", "runs", "out"):
        parser.add_argument(f"--{flag}", type=Path, required=True)
    book = parser.add_mutually_exclusive_group(required=True)
    book.add_argument("--orders", type=Path, help="Pinned selector's archived order tape.")
    book.add_argument("--actual-books", action="store_true", help="Use accepted archived orders and receipts.")
    parser.add_argument("--start", required=True, help="First UTC delivery date.")
    parser.add_argument("--stop", required=True, help="Exclusive UTC delivery date.")
    parser.add_argument("--calibrated", action="store_true", help="Compare the registered walk-forward calibration.")
    parser.add_argument("--fossil", action="store_true", help="Include calibration with its registered fossil feature.")
    args = parser.parse_args()
    evaluate(args.panel, args.orders, args.official, args.feeds, args.runs, args.out, start=args.start, stop=args.stop,
             calibrated=args.calibrated, fossil=args.fossil, actual_books=args.actual_books)


if __name__ == "__main__":
    main()
