"""Replay fixed-capacity tranche moves selected by forecast incremental EUR."""

from __future__ import annotations

import argparse
from dataclasses import replace
from hashlib import sha256
from pathlib import Path

import numpy as np
import pandas as pd

from research.grid_model import trading
from research.grid_model.extension_eval import _pnl_evidence
from research.grid_model.marginal_execution import _ACTIONS, _LABEL_K, _R3, _MarginalReplay, _archives, _make_labels
from research.grid_model.price_sizing import _HOURS, _MIN_ORDER, _trimmed_window
from research.grid_model.spread_veto import _evidence, _sources
from research.grid_model.study import _digest, _write_json
from research.grid_model.tranche_reallocation import _EXPERIMENT, reallocation_books
from research.grid_model.upgrade_execution import _paired
from sf_harness.evaluator import run_evaluation


_AVAILABLE = [f"available_{action}" for action in _ACTIONS]
_INPUTS = ["gate_utc", "buy_cap", "sell_cap", "da_hat", "settlement_hat", "da", "settlement", _MIN_ORDER]


def select_actions(expected_pnl: np.ndarray, available_actions: np.ndarray | None = None) -> np.ndarray:
    """Choose strictly positive expected EUR in registered action order, with 0 for hold."""
    expected = np.asarray(expected_pnl, dtype=float)
    if expected.ndim != 2 or expected.shape[1] != len(_ACTIONS):
        raise ValueError("Expected forecast incremental EUR for the four registered actions.")
    available = np.isfinite(expected)
    if available_actions is not None:
        supplied = np.asarray(available_actions, dtype=bool)
        if supplied.shape != expected.shape:
            raise ValueError("Action availability does not match forecast incremental EUR.")
        available &= supplied
    valid_pnl = np.where(available, expected, 0.0)
    winners = np.argmax(valid_pnl, axis=1)
    return np.where(valid_pnl[np.arange(len(winners)), winners] > 0, winners + 1, 0)


class _TranchePolicy:
    name = "grid_actual_books_tranche_forecast"
    DEFAULTS = {"forecast_tranche": False, "historical_cross": False, "independent": False}

    def __init__(self, fields: list[str]) -> None:
        self.fields = fields
        self._predictions = {}

    def components(self, split, mode: str = "joint") -> tuple[np.ndarray, np.ndarray]:
        from research.grid_model.tranche_forecast import predict_components

        columns = [*_INPUTS, *self.fields]
        frame = pd.concat([split.train_df[columns], split.test_df[columns]])
        # The causality probes perturb copies of future numeric inputs and labels. Hash the actual
        # exposed inputs so a fork or a later K cannot reuse a forecast from a different tape.
        key = mode, sha256(pd.util.hash_pandas_object(frame, index=True).to_numpy().tobytes()).digest()
        if key not in self._predictions:
            signed_fill, incremental_pnl = predict_components(frame, self.fields, mode=mode)
            signed_fill = np.asarray(signed_fill, dtype=float)
            incremental_pnl = np.asarray(incremental_pnl, dtype=float)
            expected_shape = (len(frame), len(_ACTIONS))
            if signed_fill.shape != expected_shape or incremental_pnl.shape != expected_shape:
                raise ValueError("The tranche forecasts do not align with the full chronological input grid.")
            first_test = len(split.train_df)
            self._predictions[key] = signed_fill[first_test:], incremental_pnl[first_test:]
        return self._predictions[key]

    def action_ids(self, split, mode: str = "joint") -> np.ndarray:
        _, expected = self.components(split, mode)
        available = split.test_df[_AVAILABLE].to_numpy(dtype=float) == 1
        return select_actions(expected, available)

    def fit_predict(self, split, params) -> np.ndarray:
        test = split.test_df
        books = test[self.fields].to_numpy(dtype=float, copy=True).reshape(len(test), -1, 3)
        if not params["forecast_tranche"]:
            return books

        if params["historical_cross"] and params["independent"]:
            raise ValueError("Choose one attribution control per run.")
        mode = "historical_cross" if params["historical_cross"] else ("independent" if params["independent"] else "joint")
        actions = self.action_ids(split, mode)
        limits = test[["buy_cap", "sell_cap", _MIN_ORDER]].to_numpy(dtype=float)
        for i in np.flatnonzero(actions):
            buy, sell, minimum = limits[i]
            choices = reallocation_books(books[i], buy_cap=buy, sell_cap=sell, minimum_mw=minimum)
            books[i] = choices[actions[i]]
        return books


class _TrancheReplay(_MarginalReplay):
    def __init__(self, *args, policy: _TranchePolicy, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.policy = policy
        self.forecast_mode = None

    def score(self, split, predictions):
        result = super().score(split, predictions)
        if self.forecast_mode is None:
            return result

        paired = split.test_df.index.normalize().isin(self._replays)
        signed_fill, expected = self.policy.components(split, self.forecast_mode)
        actions = self.policy.action_ids(split, self.forecast_mode)[paired]
        active = actions != 0
        predicted_fill = np.zeros(len(actions))
        predicted_pnl = np.zeros(len(actions))
        predicted_fill[active] = signed_fill[paired][active, actions[active] - 1]
        predicted_pnl[active] = expected[paired][active, actions[active] - 1]
        native_fill = np.concatenate([replay.actual_mwh for replay in self._replays.values()])
        native_pnl = np.concatenate([replay.actual_pnl for replay in self._replays.values()])
        result.hourly_results.update({
            "forecast_action_id": actions.tolist(),
            "predicted_signed_extra_fill_mwh": predicted_fill.tolist(),
            "predicted_incremental_pnl_eur": predicted_pnl.tolist(),
            "realized_signed_extra_fill_mwh": (np.asarray(result.hourly_results["filled_mwh"]) - native_fill).tolist(),
            "realized_incremental_pnl_eur": (np.asarray(result.hourly_results["pnl_eur"]) - native_pnl).tolist(),
        })
        return result


def evaluate(panel: Path, official: Path, feeds: Path, runs: Path, out: Path, *, start: str, stop: str,
             break_at: str | None = None, label_cache: Path | None = None) -> dict:
    first, end = pd.to_datetime([start, stop], utc=True)
    if first < _R3 or first >= end or any(stamp != stamp.normalize() for stamp in (first, end)):
        raise ValueError("Use ordered UTC delivery dates in the Round 3 180 MW phase.")
    windows = {"all": (first, end)}
    if break_at is not None:
        split_day = pd.to_datetime(break_at, utc=True)
        if not first < split_day < end or split_day != split_day.normalize():
            raise ValueError("The UTC window break must be inside the scored range.")
        windows |= {"initial": (first, split_day), "latest": (split_day, end)}

    out.mkdir(parents=True, exist_ok=True)
    labels_path = out / "tranche_reallocation_labels.json" if label_cache is None else label_cache
    labels_path.parent.mkdir(parents=True, exist_ok=True)
    history, all_paired, audit, fields = _archives(panel, official, feeds, end, out, replace(_EXPERIMENT, name="tranche_policy"))
    paired = {day: replay for day, replay in all_paired.items() if day >= first}
    if not paired:
        raise ValueError("No requested dates passed as-played receipt and auction parity.")
    history = history.join(_make_labels(history, all_paired, fields, labels_path, _EXPERIMENT))
    train, test = history.loc[history.index < first], history.loc[history.index >= first]
    periods = [day.strftime("%Y-%m-%d") for day in paired]
    phase = f"tranche_policy_as_played_{first:%Y%m%d}_{end:%Y%m%d}"
    options = {"zone": "dev", "runs_dir": runs, "check_causality": True}
    receipt, _ = run_evaluation(
        trading._TradingProblem(train, test, paired, phase, 0., True, {}, True),
        trading._ReceiptReference(), note="grid-tranche-policy:actual-receipts", **options,
    )
    _paired(receipt, periods, runs)

    policy, cache, scenarios = _TranchePolicy(fields), {}, {}
    modes = {"forecast_tranche": "joint", "historical_cross": "historical_cross", "independent": "independent"}
    for impact in trading._SCENARIOS:
        problem = _TrancheReplay(train, test, paired, phase, impact, False, cache, False,
                                 fields=fields, windows=windows, experiment=_EXPERIMENT, policy=policy)
        native, _ = run_evaluation(
            problem, policy, baseline_run_id=receipt.run_id, note=f"grid-tranche-policy:as-played:K={impact:g}", **options,
        )
        _paired(native, periods, runs)
        if (native.period_scores != receipt.period_scores or not native.gate["identical"] or
                native.extra_metrics["changed_book_hours"] != 0):
            raise ValueError("Native orders fail exact receipt parity.")
        problem.include_hindsight_ceiling = False

        def compare(mode, reference, reference_name):
            params = {"forecast_tranche": True}
            if mode != "joint":
                params[mode] = True
            problem.forecast_mode = mode if impact == _LABEL_K else None
            result, _ = run_evaluation(
                problem, policy, params=params, baseline_run_id=reference.run_id,
                note=f"grid-tranche-policy:{mode}-vs-{reference_name}:K={impact:g}", **options,
            )
            _paired(result, periods, runs)
            evidence = _evidence(result, reference)
            gains = pd.Series(evidence["daily_delta_eur"])
            dates = pd.to_datetime(gains.index, utc=True)
            evidence["by_window"] = {
                label: {**_trimmed_window(gains.loc[(dates >= lo) & (dates < hi)]),
                        "activity": {key.removeprefix(f"{label}_"): value for key, value in result.extra_metrics.items()
                                     if key.startswith(f"{label}_")}}
                for label, (lo, hi) in windows.items()
            }
            return result, evidence

        scenario = {"native_vs_receipts": _pnl_evidence(native, receipt)}
        mode_runs = {}
        for label, mode in modes.items():
            mode_runs[mode], scenario[label] = compare(mode, native, "native")
        if impact == _LABEL_K:
            scenario["joint_vs_controls"] = {}
            for control in ("historical_cross", "independent"):
                result, evidence = compare("joint", mode_runs[control], control)
                if result.period_scores != mode_runs["joint"].period_scores:
                    raise ValueError("Joint forecast policy PnL changed across paired reference runs.")
                scenario["joint_vs_controls"][control] = evidence
        scenarios[str(impact)] = scenario

    report = {
        "book_source": "as_played",
        "mechanic": "For each product, select the available tranche reallocation with greatest strictly positive "
                    "forecast incremental EUR. Hold if no supported action has positive forecast value.",
        "action_descriptions": _EXPERIMENT.action_descriptions,
        "historical_label_impact_k": _LABEL_K,
        "forecast_modes": modes,
        "historical_labels_sha256": _digest(labels_path),
        "sources": _sources(panel, None, official),
        "windows": {label: {"start_utc": lo.isoformat(), "stop_utc_exclusive": hi.isoformat()}
                    for label, (lo, hi) in windows.items()},
        "coverage": {"requested_days": int((end - first).days), "paired_days": len(paired),
                     "paired_hours": len(paired) * _HOURS, "warmup_start_utc": _R3.isoformat(),
                     "warmup_paired_days": len(all_paired) - len(paired),
                     "excluded_days": [entry for entry in audit if entry["reason"] is not None]},
        "actual_receipts": _pnl_evidence(receipt),
        "scenarios": scenarios,
    }
    _write_json(out / "tranche_policy.json", report)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("panel", "official", "feeds", "runs", "out"):
        parser.add_argument(f"--{flag}", type=Path, required=True)
    parser.add_argument("--start", required=True)
    parser.add_argument("--stop", required=True, help="Exclusive UTC delivery date.")
    parser.add_argument("--break-at", help="First UTC date of a second comparison window.")
    parser.add_argument("--label-cache", type=Path, help="Use the existing verified tranche-reallocation labels.")
    args = parser.parse_args()
    evaluate(args.panel, args.official, args.feeds, args.runs, args.out, start=args.start, stop=args.stop,
             break_at=args.break_at, label_cache=args.label_cache)


if __name__ == "__main__":
    main()
