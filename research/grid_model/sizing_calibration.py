"""Check the frozen probability-sizing simulator on the 17 reserved auction days."""

import argparse
from dataclasses import asdict
from pathlib import Path

import numpy as np
import pandas as pd

from research.grid_model import trading
from research.grid_model.execution import _PRICE_TICKS, _VOLUME_TICKS
from research.grid_model.price_sizing import _frozen_history, size_product_orders
from research.grid_model.spread_veto import _actual_actions, _actual_orders
from research.grid_model.study import _write_json
from sf_harness.core import DatasetSplit, EvaluationOutput, compute_data_fingerprint
from sf_harness.evaluator import run_evaluation
from sf_harness.store import load_summary


_START = pd.Timestamp("2027-06-19", tz="UTC")
_STOP = pd.Timestamp("2027-07-06", tz="UTC")
_DAY = pd.Timedelta(days=1)
_HOURS = 24
_MINIMUM = "minimum_order_volume_mw"
_MARGINAL_TOLERANCE = 0.5 / _PRICE_TICKS + 1e-9
_FORECAST_FIELDS = (
    "predicted_fill", "predicted_win", "predicted_margin", "scenario_fills", "effective_delta_ticks",
    "predicted_da_given_fill", "predicted_settlement_given_fill",
)


class _CalibrationForecast:
    name = "grid_original_sizing_simulator_calibration"
    DEFAULTS = {}

    def __init__(self, order_fields: list[str]) -> None:
        self.order_fields = order_fields

    def fit_predict(self, split: DatasetSplit, params: dict) -> np.ndarray:
        frame = pd.concat([split.train_df, split.test_df])
        days, errors = _frozen_history(frame)
        gate = split.test_df
        plans = gate[self.order_fields].to_numpy(dtype=float).reshape(len(gate), -1, 3)
        result = np.zeros((*plans.shape[:2], len(_FORECAST_FIELDS)))
        for position in np.flatnonzero((plans[:, :, 2] > 0).any(axis=1)):
            stamp = gate.index[position]
            row = gate.iloc[position]
            last_day = min(stamp.normalize() - 2 * _DAY, row["gate_utc"].normalize() - _DAY)
            count = int(days.searchsorted(last_day, side="right"))
            if count == 0:
                raise ValueError(f"No mature matched-hour price errors by {stamp}.")
            paired_errors = errors[:count, stamp.hour]
            plan = plans[position]
            active = plan[:, 2] > 0
            side, limit, _ = plan[active].T
            market = paired_errors + (row["da_hat"], row["settlement_hat"])
            fills = side[:, None] * (limit[:, None] - market[:, 0]) >= 0
            margins = side[:, None] * (market[:, 1] - market[:, 0])
            scenario_fills = fills.sum(axis=1)
            wins = (fills * ((margins > 0).astype(float) + 0.5 * (margins == 0))).sum(axis=1)
            mean_margin = np.divide(
                (fills * margins).sum(axis=1), scenario_fills,
                out=np.zeros(len(side)), where=scenario_fills > 0,
            )
            mean_prices = np.divide(
                fills @ market, scenario_fills[:, None],
                out=np.zeros((len(side), 2)), where=scenario_fills[:, None] > 0,
            )
            sized = size_product_orders(
                plan, paired_errors, clean_da=row["da_hat"], clean_settlement=row["settlement_hat"],
                buy_cap=row["buy_cap"], sell_cap=row["sell_cap"], minimum_mw=row[_MINIMUM],
            )
            effective_delta = np.rint((sized[active, 2] - plan[active, 2]) * _VOLUME_TICKS)
            result[position, active] = np.column_stack((
                scenario_fills / count, (wins + 0.5) / (scenario_fills + 1),
                mean_margin, scenario_fills, effective_delta, mean_prices,
            ))
        return result


def _add_weighted(report: dict, orders: pd.DataFrame, weights: str, metrics: dict[str, str]) -> None:
    weight = orders[weights].to_numpy(dtype=float)
    denominator = weight.sum()
    if denominator > 0:
        report.update({name: float(weight @ orders[column].to_numpy(dtype=float) / denominator)
                       for name, column in metrics.items()})


def _group_metrics(orders: pd.DataFrame) -> dict[str, float]:
    strict = orders.loc[~orders["marginal"]]
    comparable = orders.loc[orders["scenario_fills"] > 0]
    report = {
        "orders": len(orders),
        "native_order_mwh": orders["native_mwh"].sum(),
        "realized_filled_mwh": orders["filled_mwh"].sum(),
        "predicted_filled_mwh": (orders["native_mwh"] * orders["predicted_fill"]).sum(),
        "realized_margin_total_eur": (orders["filled_mwh"] * orders["actual_margin"]).sum(),
        "nonmarginal_order_mwh": strict["native_mwh"].sum(),
        "filled_mwh_with_simulated_fills": comparable["filled_mwh"].sum(),
    }
    _add_weighted(report, orders, "native_mwh", {
        "predicted_fill_probability": "predicted_fill", "actual_any_fill_rate": "actual_any_fill",
        "actual_filled_fraction": "actual_filled_fraction", "clean_da_error_eur_mwh": "clean_da_error",
    })
    _add_weighted(report, strict, "native_mwh", {
        "nonmarginal_predicted_fill_probability": "predicted_fill",
        "nonmarginal_actual_any_fill_rate": "actual_any_fill", "nonmarginal_actual_cross_rate": "actual_cross",
    })
    _add_weighted(report, orders, "filled_mwh", {
        "predicted_win_probability": "predicted_win", "actual_win_rate": "actual_win",
        "actual_margin_eur_mwh": "actual_margin",
    })
    _add_weighted(report, comparable, "filled_mwh", {
        "predicted_margin_eur_mwh": "predicted_margin", "comparable_actual_margin_eur_mwh": "actual_margin",
        "predicted_da_given_fill_eur_mwh": "predicted_da_given_fill",
        "comparable_actual_da_eur_mwh": "actual_da",
        "predicted_settlement_given_fill_eur_mwh": "predicted_settlement_given_fill",
        "comparable_actual_settlement_eur_mwh": "actual_settlement",
        "signed_da_term_eur_mwh": "signed_da_term",
        "signed_settlement_term_eur_mwh": "signed_settlement_term",
    })
    if "predicted_margin_eur_mwh" in report:
        np.testing.assert_allclose(
            report["signed_da_term_eur_mwh"] + report["signed_settlement_term_eur_mwh"],
            report["comparable_actual_margin_eur_mwh"] - report["predicted_margin_eur_mwh"],
            rtol=0, atol=1e-8,
        )
    return report


class _CalibrationProblem:
    name = "grid_sizing_calibration_20270619_20270706"
    metric_name = "negative_daily_native_mw_weighted_any_fill_brier"
    higher_is_better = True

    def __init__(self, train: pd.DataFrame, test: pd.DataFrame, replays: dict, order_fields: list[str]) -> None:
        self.train, self.test, self.replays = train, test, replays
        self.features = [*trading._FEATURES, _MINIMUM, *order_fields]

    def load_full_data(self, allow_holdout: bool = False) -> pd.DataFrame:
        return pd.concat([self.train, self.test])

    def load_split(self, zone: str) -> DatasetSplit:
        if zone != "dev":
            raise ValueError("The sizing calibration diagnostic uses the harness dev zone.")
        return DatasetSplit(zone, self.train, self.test, "settlement", trading._TIME, self.features, _HOURS)

    def score(self, split: DatasetSplit, predictions: np.ndarray) -> EvaluationOutput:
        if not np.isfinite(predictions).all():
            raise ValueError("Nonfinite paired-error simulator output.")
        records = []
        for position, stamp in enumerate(split.test_df.index):
            day = stamp.normalize()
            replay = self.replays[day]
            hour = stamp.hour
            da, settlement = replay.da[hour], replay.settlement[hour]
            for slot, order in enumerate(replay.old_orders[hour]):
                side = 1 if order["side"] == "buy" else -1
                size = float(order["volume_mw"])
                if size <= 0:
                    continue
                filled = abs(float(order["energy_mwh"]))
                margin = side * (settlement - da)
                limit_distance = side * (float(order["price_eur_mwh"]) - da)
                records.append({
                    "day": day, "side": order["side"], "native_mwh": size, "filled_mwh": filled,
                    "actual_any_fill": filled > 0, "actual_filled_fraction": filled / size,
                    "actual_win": 1.0 if margin > 0 else 0.5 if margin == 0 else 0.0,
                    "actual_margin": margin, "actual_da": da, "actual_settlement": settlement,
                    "actual_cross": limit_distance > 0,
                    "marginal": abs(limit_distance) <= _MARGINAL_TOLERANCE,
                    "clean_da_error": split.test_df["da_hat"].iat[position] - da,
                    **dict(zip(_FORECAST_FIELDS, predictions[position, slot], strict=True)),
                })
        orders = pd.DataFrame.from_records(records)
        direction = orders["side"].map({"buy": 1, "sell": -1})
        orders["signed_da_term"] = direction * (orders["predicted_da_given_fill"] - orders["actual_da"])
        orders["signed_settlement_term"] = direction * (
            orders["actual_settlement"] - orders["predicted_settlement_given_fill"]
        )
        orders["weighted_brier"] = orders["native_mwh"] * (orders["predicted_fill"] - orders["actual_any_fill"]) ** 2
        daily = orders.groupby("day", sort=True)[["weighted_brier", "native_mwh"]].sum()
        period_ids = daily.index.strftime("%Y-%m-%d").tolist()
        if len(period_ids) != (_STOP - _START).days:
            raise ValueError("Expected submitted orders on each of the 17 receipt-verified dates.")
        metrics = {}
        for side in ("buy", "sell"):
            book = orders.loc[orders["side"].eq(side)]
            recommendation = book["predicted_win"] - 0.5
            effective = book["effective_delta_ticks"]
            groups = {
                "all": book,
                "cut": book.loc[recommendation.lt(0)],
                "grow": book.loc[recommendation.gt(0)],
                "neutral": book.loc[recommendation.eq(0)],
                "effective_cut": book.loc[effective.lt(0)],
                "effective_grow": book.loc[effective.gt(0)],
                "effective_neutral": book.loc[effective.eq(0)],
            }
            for group, selected in groups.items():
                metrics.update({f"{side}.{group}.{key}": val for key, val in _group_metrics(selected).items()})
        fingerprint = compute_data_fingerprint(
            self.name, split.zone, period_ids, orders[["filled_mwh", "actual_margin"]].to_numpy(dtype=float),
            {"receipts_and_curves": [replay.fingerprint for replay in self.replays.values()]},
        )
        return EvaluationOutput(
            self.metric_name, True, period_ids, -(daily["weighted_brier"] / daily["native_mwh"]).to_numpy(),
            fingerprint, extra_metrics=metrics,
        )


def evaluate(panel: Path, official: Path, feeds: Path, runs: Path, out: Path) -> dict:
    frame = pd.read_parquet(panel, columns=[*trading._FEATURES[:-1], "da", "settlement", "team_mwh"],
                            filters=[("delivery_utc", "<", _STOP.to_pydatetime())]).sort_index()
    index = frame.index
    if not isinstance(index, pd.DatetimeIndex) or str(index.tz) != "UTC" or not index.is_unique:
        raise ValueError("Expected the unique UTC hourly forecast panel.")
    expected = pd.date_range(index[0].normalize(), _STOP, inclusive="left", freq="h", unit=index.unit)
    if index[0] > pd.Timestamp("2026-11-23", tz="UTC") or not index.equals(expected):
        raise ValueError("Expected the complete 180 MW history and 17 reserved delivery days.")
    train = frame.loc[index < _START].assign(**{trading._TIME: index[index < _START]})
    out.mkdir(parents=True, exist_ok=True)
    test, replays, audits = trading._prepare_cached(frame.loc[index >= _START], official, feeds, out)
    excluded = [audit for audit in audits if audit["status"] != "paired"]
    if excluded:
        raise ValueError(f"Missing native receipt or curve parity: {excluded}.")
    books = {}
    test[_MINIMUM] = 1 / _VOLUME_TICKS
    for day, rows in test.groupby(test.index.normalize(), sort=True):
        _, orders = _actual_orders(rows, replays[day], official)
        published = trading._read(official / f"{day.date()}.json.gz")["brief"]["order_constraints"]
        test.loc[rows.index, _MINIMUM] = float(published.get("min_order_volume_mw", 1 / _VOLUME_TICKS))
        if not rows["gate_utc"].notna().all() or rows["gate_utc"].nunique() != 1 or rows["gate_utc"].iat[0] >= day:
            raise ValueError(f"Invalid pre-delivery gate on {day.date()}.")
        books[str(day.date())] = orders
    actions, fields = _actual_actions(test, books)
    problem = _CalibrationProblem(train, test.join(actions), replays, fields)
    summary, _ = run_evaluation(
        problem, _CalibrationForecast(fields), zone="dev", runs_dir=runs, check_causality=True,
        note="grid-sizing-calibration:original-paired-errors:reserved-17-days",
    )
    saved = load_summary(summary.run_id, runs_dir=runs)
    if saved != asdict(summary) or not saved["causality_checked"] or saved["n_periods"] != 17:
        raise ValueError(f"Saved calibration evidence disagrees with {summary.run_id}.")
    groups = {}
    for key, value in saved["extra_metrics"].items():
        side, group, metric = key.split(".", maxsplit=2)
        groups.setdefault(side, {}).setdefault(group, {})[metric] = value
    report = {
        "run_id": saved["run_id"], "period_ids": saved["period_ids"], "causality_checked": True,
        "daily_native_mw_weighted_any_fill_brier": -saved["mean_score"], "groups": groups,
        "definitions": {
            "fill": "Simulated historical limit crossing versus any positive receipt fill, weighted by submitted MWh. Actual fill fraction uses the same weights.",
            "nonmarginal": "Observed DA differs from the order limit by over half a published price tick. Crossing rates use the native released DA.",
            "profit": "Predicted Jeffreys win probability and realized signed margin win score, with ties half. Both use the same actual filled MWh weights.",
            "margin": "Predicted and realized mean signed RT minus DA in EUR/MWh on orders with simulated fills, weighted by actual filled MWh.",
            "margin_terms": "The comparable DA and settlement prices use the same filled-MWh weights as margin. Signed terms sum to actual minus predicted margin.",
            "groups": "Cut and grow use the pre-cap sizing signal. Effective groups use executed sizing after cap allocation and volume precision.",
        },
    }
    _write_json(out / "sizing_calibration.json", report)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("panel", "official", "feeds", "runs", "out"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    args = parser.parse_args()
    evaluate(args.panel, args.official, args.feeds, args.runs, args.out)


if __name__ == "__main__":
    main()
