"""Score the frozen tranche model's additional fill and unit margin separately."""

import argparse
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from research.grid_model import execution, trading, tranche_forecast, tranche_policy
from research.grid_model.component_evals import _evidence
from research.grid_model.marginal_execution import _ACTIONS, _LABEL_K, _MIN_ORDER, _R3, _archives
from research.grid_model.study import _write_json
from research.grid_model.tranche_reallocation import _EXPERIMENT, reallocation_books
from sf_harness.core import DatasetSplit, EvaluationOutput, compute_data_fingerprint
from sf_harness.evaluator import run_evaluation
from sf_harness.store import load_summary


_FILL_TOLERANCE = 1e-8
_PNL_TOLERANCE = 1e-8
_HOURS = trading._HOURS


@dataclass(frozen=True)
class _Labels:
    available: np.ndarray
    fill: np.ndarray
    pnl: np.ndarray
    native_spread: np.ndarray
    position: np.ndarray
    da_reclear: np.ndarray
    rt_impact: np.ndarray
    receipt_reconciliation: np.ndarray


def _realized_actions(test: pd.DataFrame, replays: dict, fields: list[str]) -> _Labels:
    shape = (len(test), len(_ACTIONS))
    available = np.zeros(shape, dtype=bool)
    fill, pnl, native_spread = np.zeros(shape), np.zeros(shape), np.zeros(shape)
    position, da_reclear, rt_impact, receipts = (np.zeros(shape) for _ in range(4))
    plans = test[fields].to_numpy(dtype=float).reshape(len(test), -1, 3)
    caps = test[["buy_cap", "sell_cap", _MIN_ORDER]].to_numpy(dtype=float)
    for row, (when, native, (buy, sell, minimum)) in enumerate(zip(test.index, plans, caps, strict=True)):
        replay = replays[when.normalize()]
        hour = when.hour
        base_fill = replay.actual_mwh[hour]
        base_da, base_rt = replay.da[hour], replay.settlement[hour]
        base_pnl = replay.actual_pnl[hour]
        spread = base_rt - base_da
        native_spread[row] = spread
        books = reallocation_books(native, buy_cap=buy, sell_cap=sell, minimum_mw=minimum)
        for action, book in enumerate(books[1:]):
            if np.array_equal(book, native):
                continue
            proposed = [
                {"side": "buy" if side == 1 else "sell", "price_eur_mwh": price, "volume_mw": volume}
                for side, price, volume in book if volume > 0
            ]
            da, new_fill = execution.reclear_hour(replay.curves[hour], replay.old_orders[hour], proposed)
            if np.isclose(da, base_da, atol=0.5 / execution._PRICE_TICKS + 1e-9, rtol=0):
                da = base_da
            delta_fill = new_fill - base_fill
            rt = base_rt - _LABEL_K * delta_fill
            available[row, action] = True
            fill[row, action] = delta_fill
            pnl[row, action] = (new_fill * (rt - da) if new_fill != 0 else 0.0) - base_pnl
            position[row, action] = delta_fill * spread
            da_reclear[row, action] = -new_fill * (da - base_da) if new_fill != 0 else 0.0
            rt_impact[row, action] = new_fill * (rt - base_rt)
            receipts[row, action] = base_fill * spread - base_pnl
    if not np.isfinite([fill, pnl, native_spread]).all():
        raise ValueError("Nonfinite tranche re-clear label.")
    np.testing.assert_allclose(pnl, position + da_reclear + rt_impact + receipts, rtol=0, atol=1e-8)
    return _Labels(available, fill, pnl, native_spread, position, da_reclear, rt_impact, receipts)


class _Forecast:
    DEFAULTS = {"tranche_forecast": False}

    def __init__(self, fields: list[str], name: str) -> None:
        self.fields, self.name = fields, name

    def fit_predict(self, split: DatasetSplit, params: dict) -> np.ndarray:
        n = len(split.test_df)
        if not params["tranche_forecast"]:
            return np.zeros((n, len(_ACTIONS), 3))
        frame = pd.concat([split.train_df, split.test_df])
        fill, pnl = tranche_forecast.predict_components(frame, self.fields)
        historical_fill, _ = tranche_forecast.predict_components(frame, self.fields, mode="historical_cross")
        return np.stack((fill[-n:], pnl[-n:], historical_fill[-n:]), axis=2)


def _group(labels: _Labels, pred_fill: np.ndarray, pred_pnl: np.ndarray, mask: np.ndarray) -> dict:
    actual_fill, actual_pnl = labels.fill[mask], labels.pnl[mask]
    forecast_fill, forecast_pnl = pred_fill[mask], pred_pnl[mask]
    actual_nonzero = np.abs(actual_fill) > _FILL_TOLERANCE
    forecast_nonzero = np.abs(forecast_fill) > _FILL_TOLERANCE
    comparable = actual_nonzero & forecast_nonzero
    group = {
        "product_hours": int(mask.any(axis=1).sum()),
        "action_opportunities": int(mask.sum()),
        "realized_nonzero_fill_actions": int(actual_nonzero.sum()),
        "predicted_nonzero_fill_actions": int(forecast_nonzero.sum()),
        "comparable_margin_actions": int(comparable.sum()),
        "predicted_signed_fill_mwh": float(forecast_fill.sum()),
        "realized_signed_fill_mwh": float(actual_fill.sum()),
        "predicted_absolute_fill_mwh": float(np.abs(forecast_fill).sum()),
        "realized_absolute_fill_mwh": float(np.abs(actual_fill).sum()),
        "predicted_incremental_pnl_eur": float(forecast_pnl.sum()),
        "realized_incremental_pnl_eur": float(actual_pnl.sum()),
        "realized_position_at_native_spread_eur": float(labels.position[mask].sum()),
        "realized_da_reclear_eur": float(labels.da_reclear[mask].sum()),
        "realized_rt_impact_eur": float(labels.rt_impact[mask].sum()),
        "realized_receipt_reconciliation_eur": float(labels.receipt_reconciliation[mask].sum()),
    }
    if mask.any():
        group.update(
            fill_mae_mwh=float(np.abs(forecast_fill - actual_fill).mean()),
            zero_fill_mae_mwh=float(np.abs(actual_fill).mean()),
            fill_event_accuracy=float((actual_nonzero == forecast_nonzero).mean()),
        )
    if actual_nonzero.any():
        sign_match = forecast_nonzero & (np.sign(forecast_fill) == np.sign(actual_fill))
        group["fill_sign_accuracy_on_realized_nonzero"] = float(sign_match[actual_nonzero].mean())
    if comparable.any():
        weights = np.abs(actual_fill[comparable])
        predicted_margin = forecast_pnl[comparable] / forecast_fill[comparable]
        realized_margin = actual_pnl[comparable] / actual_fill[comparable]
        group.update(
            comparable_margin_weight_mwh=float(weights.sum()),
            predicted_unit_margin_eur_mwh=float(np.average(predicted_margin, weights=weights)),
            realized_unit_margin_eur_mwh=float(np.average(realized_margin, weights=weights)),
            unit_margin_mae_eur_mwh=float(np.average(np.abs(predicted_margin - realized_margin), weights=weights)),
            comparable_native_spread_eur_mwh=float(np.average(labels.native_spread[mask][comparable], weights=weights)),
        )
    return group


def _diagnose(labels: _Labels, pred_fill: np.ndarray, pred_pnl: np.ndarray) -> dict:
    choices = tranche_policy.select_actions(pred_pnl, labels.available)
    selected = choices[:, None] == np.arange(1, len(_ACTIONS) + 1)
    fill_changed = np.abs(labels.fill) > _FILL_TOLERANCE
    true_opportunities = labels.available & fill_changed & (labels.pnl > _PNL_TOLERANCE)
    masks = {
        "available": labels.available,
        "realized_fill_changed": labels.available & fill_changed,
        "true_opportunities": true_opportunities,
        "selected": selected,
        "selected_fill_changed": selected & fill_changed,
        "selected_true_opportunities": selected & true_opportunities,
        **{name: labels.available & (np.arange(len(_ACTIONS)) == action)
           for action, name in enumerate(_ACTIONS)},
    }
    metrics = {f"{group}.{key}": value for group, mask in masks.items()
               for key, value in _group(labels, pred_fill, pred_pnl, mask).items()}
    # Keep hold as the fallback and count tied realized payoffs as equally good.
    # Only fill-changing opportunities enter the hindsight ranking.
    actual_values = np.where(true_opportunities, labels.pnl, 0.0)
    best_action = actual_values.argmax(axis=1)
    rows = np.arange(len(best_action))
    best = actual_values[rows, best_action]
    selected_pnl = np.where(selected, labels.pnl, 0.0).sum(axis=1)
    regret = np.maximum(best - selected_pnl, 0.0)
    missed = (best > _PNL_TOLERANCE) & (regret > _PNL_TOLERANCE)
    no_predicted_fill = np.abs(pred_fill[rows, best_action]) <= _FILL_TOLERANCE
    nonpositive_pnl = pred_pnl[rows, best_action] <= 0.0
    buckets = {
        "missed_no_predicted_fill": missed & no_predicted_fill,
        "missed_nonpositive_predicted_pnl": missed & ~no_predicted_fill & nonpositive_pnl,
        "missed_ranked_below_selected": missed & ~no_predicted_fill & ~nonpositive_pnl,
    }
    metrics["hindsight.best_true_opportunity_pnl_eur"] = float(best.sum())
    metrics["hindsight.true_opportunity_hours"] = int((best > _PNL_TOLERANCE).sum())
    for name, mask in buckets.items():
        metrics[f"hindsight.{name}_hours"] = int(mask.sum())
        metrics[f"hindsight.{name}_pnl_gap_eur"] = float(regret[mask].sum())
    return metrics


class _Problem:
    metric_name = "negative_daily_available_tranche_fill_mae_mwh"
    higher_is_better = True

    def __init__(self, train, test, labels: _Labels, fields: list[str], name: str) -> None:
        self.train, self.test, self.labels, self.name = train, test, labels, name
        self.features = [*trading._FEATURES, _MIN_ORDER, *fields]

    def load_full_data(self, allow_holdout: bool = False) -> pd.DataFrame:
        return pd.concat([self.train, self.test])

    def load_split(self, zone: str) -> DatasetSplit:
        if zone != "dev":
            raise ValueError("Tranche diagnostics use the harness dev zone.")
        return DatasetSplit(zone, self.train, self.test, "settlement", trading._TIME, self.features, _HOURS)

    def score(self, split: DatasetSplit, predictions: np.ndarray) -> EvaluationOutput:
        if predictions.shape != (*self.labels.fill.shape, 3) or not np.isfinite(predictions).all():
            raise ValueError("Expected finite joint fill, incremental EUR, and historical crossing fill predictions.")
        pred_fill, pred_pnl = predictions[:, :, 0], predictions[:, :, 1]
        daily_count = self.labels.available.reshape(-1, _HOURS, len(_ACTIONS)).sum(axis=(1, 2))
        if (daily_count == 0).any():
            raise ValueError("A scored delivery day had no available tranche actions.")

        def daily_mae(fill):
            error = np.where(self.labels.available, np.abs(fill - self.labels.fill), 0.0)
            return error.reshape(-1, _HOURS, len(_ACTIONS)).sum(axis=(1, 2)) / daily_count

        joint_mae = daily_mae(pred_fill)
        historical_mae = daily_mae(predictions[:, :, 2])
        metrics = _diagnose(self.labels, pred_fill, pred_pnl)
        metrics.update({
            "fill_controls.joint_daily_mae_mwh": float(joint_mae.mean()),
            "fill_controls.historical_cross_daily_mae_mwh": float(historical_mae.mean()),
            "fill_controls.zero_daily_mae_mwh": float(daily_mae(0.0).mean()),
            "fill_controls.joint_mae_gain_vs_historical_cross_mwh": float((historical_mae - joint_mae).mean()),
        })
        periods = split.test_df.index[::_HOURS].strftime("%Y-%m-%d").tolist()
        fingerprint = compute_data_fingerprint(
            self.name, split.zone, periods, np.stack((self.labels.fill, self.labels.pnl)),
            {"available": self.labels.available.tolist(), "impact_k": _LABEL_K},
        )
        return EvaluationOutput(
            self.metric_name, True, periods, -joint_mae, fingerprint, extra_metrics=metrics,
        )


def evaluate(panel: Path, official: Path, feeds: Path, runs: Path, out: Path, *, start: str, stop: str) -> dict:
    first, end = pd.to_datetime([start, stop], utc=True)
    if first <= _R3 or first >= end or any(day != day.normalize() for day in (first, end)):
        raise ValueError("Expected UTC delivery dates with a complete earlier calibration prefix.")
    out.mkdir(parents=True, exist_ok=True)
    history, replays, audit, fields = _archives(panel, official, feeds, end, out, _EXPERIMENT)
    excluded = [day for day in audit if day["day"] >= first.date().isoformat() and day["reason"] is not None]
    if excluded:
        raise ValueError(f"The reserved native books or receipts failed parity: {excluded}.")
    train, test = history.loc[history.index < first], history.loc[history.index >= first]
    labels = _realized_actions(test, replays, fields)
    phase = f"grid_tranche_diagnostic_{first:%Y%m%d}_{end:%Y%m%d}"
    problem = _Problem(train, test, labels, fields, phase)
    arms, baseline = {}, None
    for name, active in (("zero", False), ("tranche", True)):
        summary, _ = run_evaluation(
            problem, _Forecast(fields, f"{phase}_{name}"), params={"tranche_forecast": active},
            zone="dev", runs_dir=runs, baseline_run_id=baseline, check_causality=True,
            note=f"tranche-fill-margin-diagnostic:{name}",
        )
        saved = load_summary(summary.run_id, runs_dir=runs)
        linked = None if saved["gate"] is None else saved["gate"]["baseline_run_id"]
        if (saved != asdict(summary) or linked != baseline or not saved["causality_checked"]
                or saved["n_periods"] != (end - first).days):
            raise ValueError(f"Saved diagnostic verification failed for {summary.run_id}.")
        arms[name] = _evidence(summary)
        baseline = summary.run_id
    groups = {}
    for key, value in saved["extra_metrics"].items():
        group, metric = key.split(".", maxsplit=1)
        groups.setdefault(group, {})[metric] = value
    report = {
        "window": {"start_utc": first.isoformat(), "stop_utc_exclusive": end.isoformat()},
        "period_ids": saved["period_ids"], "impact_k": _LABEL_K, "fill_mae": arms, "groups": groups,
        "definitions": {
            "mae": "Daily mean absolute signed MWh error across available hour-action pairs, then average days.",
            "historical_cross": "Use uncentered same-hour historical DA for crossing. Compare its signed fill MAE on the same available actions.",
            "unit_margin": "Incremental EUR divided by signed additional MWh. The realized value includes changes to the clearing price on the whole book and incremental RT impact. Compare nonzero predicted and actual fills using absolute realized additional MWh as weights.",
            "true_opportunities": "Available actions with nonzero realized fill change and positive realized incremental PnL.",
            "hindsight": "Best realized true opportunity per product or hold. Bucket missed value by unsupported predicted fill, nonpositive predicted PnL, or relative ranking.",
        },
    }
    _write_json(out / "tranche_diagnostic.json", report)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("panel", "official", "feeds", "runs", "out"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--start", required=True)
    parser.add_argument("--stop", required=True, help="Exclusive UTC delivery date.")
    args = parser.parse_args()
    evaluate(args.panel, args.official, args.feeds, args.runs, args.out, start=args.start, stop=args.stop)


if __name__ == "__main__":
    main()
