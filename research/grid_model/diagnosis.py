"""Diagnose the frozen book on the receipt-verified confirmation window."""

from __future__ import annotations

import argparse
from hashlib import file_digest
import json
from pathlib import Path

import numpy as np
import pandas as pd

from research.grid_model import trading
from sf_harness.core import DatasetSplit, EvaluationOutput
from sf_harness.evaluator import run_evaluation
from sf_harness.store import load_summary


_K = 0.02
_DAYS = 131
_HOURS = 24


def _basis_metrics(
    metrics: dict[str, float],
    prefix: str,
    observations: np.ndarray,
    forecasts: np.ndarray,
    mask: np.ndarray,
) -> None:
    valid = mask & np.isfinite(observations).all(axis=1) & np.isfinite(forecasts).all(axis=1)
    metrics[f"{prefix}_hours"] = int(valid.sum())
    if not valid.any():
        return
    da, rt = observations[valid].T
    da_hat, rt_hat = forecasts[valid].T
    observed_basis, predicted_basis = rt - da, rt_hat - da_hat
    da_error, rt_error = da_hat - da, rt_hat - rt
    spread_error = rt_error - da_error
    signed = (observed_basis != 0) & (predicted_basis != 0)
    values = {
        "da_mae": np.abs(da_error).mean(),
        "rt_mae": np.abs(rt_error).mean(),
        "basis_mae": np.abs(spread_error).mean(),
        "basis_bias_predicted_minus_observed": spread_error.mean(),
        "basis_mse": np.mean(spread_error**2),
        "da_error_mse_term": np.mean(da_error**2),
        "rt_error_mse_term": np.mean(rt_error**2),
        "da_rt_mse_cross_term": -2 * np.mean(da_error * rt_error),
        "nonzero_basis_sign_hours": int(signed.sum()),
    }
    if signed.any():
        paths_agree = np.sign(predicted_basis[signed]) == np.sign(observed_basis[signed])
        values["basis_sign_accuracy"] = paths_agree.mean()
    if np.std(observed_basis) > 0 and np.std(predicted_basis) > 0:
        values["basis_pearson"] = np.corrcoef(observed_basis, predicted_basis)[0, 1]
    metrics.update({f"{prefix}_{key}": float(value) for key, value in values.items()})


def _order_metrics(
    metrics: dict[str, float],
    prefix: str,
    positions: np.ndarray,
    pnl: np.ndarray,
    submitted: np.ndarray,
    official_basis: np.ndarray,
    gross_cap_opportunity: np.ndarray,
    days: int,
) -> None:
    filled = positions != 0
    signed = filled & (official_basis != 0)
    values = {
        "mean_signed_net_fill_mwh_day": positions.sum() / days,
        "mean_absolute_net_fill_mwh_day": np.abs(positions).sum() / days,
        "mean_absolute_net_fill_mwh_hour": np.abs(positions).mean(),
        "submitted_hours": int(submitted.sum()),
        "net_filled_hours": int(filled.sum()),
        "net_filled_hour_share": filled.mean(),
        "adverse_net_filled_hours": int((filled & (pnl < 0)).sum()),
        "gross_cap_opportunity_on_no_order_hours_eur": gross_cap_opportunity[~submitted].sum(),
        "gross_cap_opportunity_on_no_net_fill_hours_eur": gross_cap_opportunity[~filled].sum(),
        "gross_cap_opportunity_on_order_no_net_fill_hours_eur": gross_cap_opportunity[submitted & ~filled].sum(),
    }
    if submitted.any():
        values["net_fill_share_of_submitted_hours"] = (filled & submitted).sum() / submitted.sum()
    if filled.any():
        values["adverse_share_of_net_filled_hours"] = (pnl[filled] < 0).mean()
        values["mean_eur_per_absolute_net_filled_mwh"] = pnl.sum() / np.abs(positions).sum()
    if signed.any():
        values["opposite_official_basis_share_of_signed_fills"] = (
            np.sign(positions[signed]) != np.sign(official_basis[signed])
        ).mean()
    metrics.update({f"{prefix}_{key}": float(value) for key, value in values.items()})


class _DiagnosisProblem(trading._TradingProblem):
    """Attach forecast and participation diagnostics to the unchanged PnL score."""

    def score(self, split: DatasetSplit, y_pred: np.ndarray) -> EvaluationOutput:
        output = super().score(split, y_pred)
        timestamps = pd.DatetimeIndex(pd.to_datetime(output.timestamps, utc=True))
        offsets = split.test_df.index.get_indexer(timestamps)
        if (offsets < 0).any() or len(offsets) != _DAYS * _HOURS:
            raise ValueError("Expected the same 131 complete parity-verified days as the trade run.")

        rows = split.test_df.loc[timestamps]
        prices = ["da", "settlement"]
        observed = rows[prices].to_numpy(float)
        forecasts = rows[["da_hat", "settlement_hat"]].to_numpy(float)
        full_truth = pd.concat([split.train_df[prices], split.test_df[prices]])
        anchor = full_truth.reindex(timestamps - pd.Timedelta(days=2)).to_numpy(float)
        observed_basis = observed[:, 1] - observed[:, 0]
        predicted_basis = forecasts[:, 1] - forecasts[:, 0]
        historical = [self._replays[day] for day in timestamps[::_HOURS]]
        receipt_fills = np.concatenate([day.actual_mwh for day in historical])
        receipt_pnl = np.concatenate([day.actual_pnl for day in historical])
        receipt_orders = np.array([
            any(float(order["volume_mw"]) > 0 for order in orders)
            for day in historical for orders in day.old_orders
        ])
        traces = output.hourly_results
        frozen_fills = np.asarray(traces["filled_mwh"])
        frozen_orders = (y_pred[offsets, :, 1] > 0).any(axis=1)
        frozen_pnl = np.asarray(traces["pnl_eur"])
        frozen_filled = frozen_fills != 0
        all_hours = np.ones(len(rows), dtype=bool)
        metrics = output.extra_metrics
        for prefix, predictions, hours in (
            ("frozen_all", forecasts, all_hours),
            ("d2_anchor_all", anchor, all_hours),
            ("frozen_net_filled", forecasts, frozen_filled),
            ("frozen_no_order", forecasts, ~frozen_orders),
            ("frozen_order_no_net_fill", forecasts, frozen_orders & ~frozen_filled),
            ("frozen_on_receipt_net_fills", forecasts, receipt_fills != 0),
        ):
            _basis_metrics(metrics, prefix, observed, predictions, hours)

        cap_buy = rows["buy_cap"].to_numpy(float)
        cap_sell = rows["sell_cap"].to_numpy(float)
        orderable = rows[trading._COUNT].to_numpy(float) > 0
        # Hindsight gross opportunities use the observed basis and the best
        # side's cap. They do not model alternative clearing or self-impact.
        gross = np.where(orderable, np.maximum(cap_buy * observed_basis, -cap_sell * observed_basis), 0)
        metrics["gross_cap_opportunity_all_hours_eur"] = float(gross.sum())
        for name, fills, pnl, orders in (
            ("frozen", frozen_fills, frozen_pnl, frozen_orders),
            ("receipt", receipt_fills, receipt_pnl, receipt_orders),
        ):
            _order_metrics(metrics, name, fills, pnl, orders, observed_basis, gross, len(historical))

        # Use zero on unfilled products, including any auction with no finite price.
        recleared_da = np.asarray(traces["da"])
        adjusted_rt = np.asarray(traces["settlement"])
        da_reclear = -frozen_fills[frozen_filled] * (recleared_da - observed[:, 0])[frozen_filled]
        rt_impact = frozen_fills * (adjusted_rt - observed[:, 1])
        position = (frozen_fills - receipt_fills) * observed_basis
        expected = frozen_fills * predicted_basis
        da_forecast = -frozen_fills * (observed[:, 0] - forecasts[:, 0])
        rt_forecast = frozen_fills * (observed[:, 1] - forecasts[:, 1])
        pnl_difference = frozen_pnl.sum() - receipt_pnl.sum()
        reconciled_difference = position.sum() + da_reclear.sum() + rt_impact.sum()
        metrics.update(
            frozen_vs_receipt_position_at_observed_basis_eur=float(position.sum()),
            frozen_da_reclear_effect_eur=float(da_reclear.sum()),
            frozen_incremental_rt_impact_effect_eur=float(rt_impact.sum()),
            frozen_vs_receipt_decomposition_residual_eur=float(
                pnl_difference - reconciled_difference
            ),
            frozen_basis_forecast_value_at_replayed_fills_eur=float(expected.sum()),
            frozen_da_forecast_error_effect_at_replayed_fills_eur=float(da_forecast.sum()),
            frozen_rt_forecast_error_effect_at_replayed_fills_eur=float(rt_forecast.sum()),
        )
        return output


def diagnose(study_dir: Path, official: Path, feeds: Path, runs_dir: Path) -> dict:
    frozen = trading._read_json(study_dir / "frozen.json")
    replay = trading._read_json(study_dir / "trading.json")
    metadata = trading._read_json(study_dir / "panel_predictions.json")
    source = study_dir / "panel_predictions.parquet"
    with source.open("rb") as data:
        panel_hash = file_digest(data, "sha256").hexdigest()
    if metadata["key"] != frozen or metadata["sha256"] != panel_hash:
        raise ValueError("Prediction panel differs from the frozen study.")

    panel = pd.read_parquet(source)
    predictors, replays, _ = trading._prepare_cached(panel, official, feeds, study_dir)
    cutoff = pd.Timestamp(frozen["provenance"]["selection_stop_utc_exclusive"])
    if replay["confirmation_start_utc"] != cutoff.isoformat():
        raise ValueError("Trading and frozen confirmation windows differ.")
    before = predictors.index < cutoff
    prior, later = predictors.loc[before], predictors.loc[~before]
    if len(later) != _DAYS * _HOURS or not all(day in replays for day in later.index[::_HOURS]):
        raise ValueError("Diagnosis requires all 131 parity-verified confirmation days.")

    confirmation = replay["confirmation"]
    receipt_id = confirmation["incumbent"]["run_id"]
    original_id = confirmation["paired_error"][str(_K)]["run_id"]
    original = load_summary(original_id, runs_dir=runs_dir)
    problem = _DiagnosisProblem(prior, later, replays, "confirmation", _K, False, {}, True)
    summary, _ = run_evaluation(
        problem,
        trading.FrozenTradingPolicy("grid_trading_paired_error_diagnosis"),
        params={"paired_error_book": True},
        baseline_run_id=receipt_id,
        zone="dev",
        check_causality=True,
        runs_dir=runs_dir,
        note="grid-trading:confirmation-diagnosis-incremental-rt-K=0.02",
    )
    saved = load_summary(summary.run_id, runs_dir=runs_dir)
    if saved["period_ids"] != original["period_ids"] or saved["data_fingerprint"] != original["data_fingerprint"]:
        raise ValueError("Diagnosis coverage differs from the canonical trade run.")
    np.testing.assert_allclose(saved["period_scores"], original["period_scores"], rtol=0, atol=1e-6)
    receipt = load_summary(receipt_id, runs_dir=runs_dir)
    return {
        "run_id": summary.run_id,
        "original_frozen_run_id": original_id,
        "receipt_run_id": receipt_id,
        "window_first_utc_day": saved["period_ids"][0],
        "window_last_utc_day": saved["period_ids"][-1],
        "paired_days": saved["n_periods"],
        "frozen_mean_pnl_eur_day": saved["mean_score"],
        "receipt_mean_pnl_eur_day": receipt["mean_score"],
        "frozen_minus_receipt_eur_day": saved["gate"]["raw_delta"],
        "gross_cap_opportunity_definition": (
            "Fixed observed prices, best side's published cap and realized basis. "
            "Hindsight gross amount before fills or market impact."
        ),
        "extra_metrics": saved["extra_metrics"],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--study-dir", type=Path, required=True)
    parser.add_argument("--official", type=Path, required=True)
    parser.add_argument("--feeds", type=Path, required=True)
    parser.add_argument("--runs-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = diagnose(args.study_dir, args.official, args.feeds, args.runs_dir)
    if args.output is not None:
        trading._write_json(args.output, report)
    print(json.dumps(report, allow_nan=False))


if __name__ == "__main__":
    main()
