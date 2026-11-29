"""Replay one production spread substitution around the frozen auction center."""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from research.grid_model.component_evals import _cutoff, _validate_hours
from research.grid_model.study import _digest, _read_json, _write_json
from research.grid_model.trading import evaluate_trade_variant
from research.grid_model.transfer import PINNED_ORIGIN, _PRODUCTION_FORECAST, _paired_accuracy
from sf_harness.store import load_summary


_VARIANT = "production_relative_spread"


def _inputs(study_dir):
    frozen = _read_json(study_dir / "frozen.json")
    frozen_path = study_dir / "panel_predictions.parquet"
    frozen_meta = _read_json(frozen_path.with_suffix(".json"))
    if frozen_meta["key"] != frozen or frozen_meta["sha256"] != _digest(frozen_path):
        raise ValueError("Frozen forecasts do not match their recorded hash and configuration.")

    provenance = _read_json(study_dir / "production_provenance.json")
    transfer = _read_json(study_dir / "production_transfer.json")
    if transfer["production_origin"] != PINNED_ORIGIN or transfer["active_selector"] != provenance:
        raise ValueError("Production forecasts differ from the verified selector provenance.")
    if (provenance["production_orders_sha256"] != _digest(study_dir / "production_orders.jsonl.gz")
            or provenance["production_forecasts_sha256"] != _digest(study_dir / "production_forecasts.parquet")):
        raise ValueError("Saved production outcomes do not match their recorded hashes.")

    frame = pd.read_parquet(frozen_path)
    production = pd.read_parquet(study_dir / "production_forecasts.parquet")
    _validate_hours(frame)
    if not frame.index.equals(production.index):
        raise ValueError("The original and production forecast delivery grids differ.")
    if not np.allclose(production["da"] + production["spread_hat"], production["settlement"],
                       rtol=0, atol=1e-9, equal_nan=True):
        raise ValueError("Recorded production prices do not reproduce the recorded spread.")
    return frame, production["spread_hat"], frozen, provenance


def _against_receipts(scenarios, reference_id, runs_dir):
    reference = load_summary(reference_id, runs_dir=runs_dir)
    evidence = {}
    for impact, row in scenarios.items():
        candidate = load_summary(row["run_id"], runs_dir=runs_dir)
        if any(candidate[key] != reference[key] for key in ("problem", "zone", "data_fingerprint", "period_ids")):
            raise ValueError("Receipt and variant scores use different replay days or source inputs.")
        if candidate["extra_metrics"]["incremental_rt_impact_eur_mwh_per_mw"] != float(impact):
            raise ValueError("Variant run has a different settlement impact scenario.")
        periods = pd.Index(reference["period_ids"])
        actual = np.asarray(reference["period_scores"], dtype=float)
        variant = np.asarray(candidate["period_scores"], dtype=float)
        gain = pd.Series(variant - actual, index=periods)
        without_top_five = gain.drop(gain.nlargest(5).index)
        monthly = gain.groupby(periods.str[:7]).sum()
        evidence[impact] = {
            "reference_run_id": reference_id,
            "candidate_run_id": candidate["run_id"],
            "n_days": candidate["n_periods"],
            "reference_total_eur": float(actual.sum()),
            "candidate_total_eur": float(variant.sum()),
            "total_delta_eur": float(gain.sum()),
            "delta_eur_day": float(gain.mean()),
            "delta_ex_top5_eur_day": float(without_top_five.mean()) if len(without_top_five) else None,
            "positive_months": int((monthly > 0).sum()),
            "negative_months": int((monthly < 0).sum()),
            "flat_months": int((monthly == 0).sum()),
        }
    return evidence


def evaluate_spread_transfer(study_dir: Path, official: Path, feeds: Path) -> dict:
    frame, spread, frozen, provenance = _inputs(study_dir)
    runs_dir = Path(frozen["provenance"]["runs_dir"])
    cutoff = _cutoff(frame, frozen["selection_days"])
    available = np.isfinite(spread)
    if not available.loc[cutoff:].all():
        raise ValueError("Production spread is missing on the fixed confirmation interval.")
    settlement = (frame["da_hat"] + spread).where(available, frame["settlement_hat"])
    accuracy = _paired_accuracy(
        frame.assign(**{_PRODUCTION_FORECAST: settlement}), cutoff, "settlement", 0.05, runs_dir, variant=_VARIANT,
    )
    trading = _read_json(study_dir / "trading.json")
    reference = trading["confirmation"]["incumbent"]["run_id"]
    swaps = evaluate_trade_variant(
        frame.assign(settlement_hat=settlement), official, feeds, frozen["selection_days"], study_dir, runs_dir,
        variant=_VARIANT,
    )["confirmation"]
    report = {
        "active_selector": provenance["name"],
        "production_origin": PINNED_ORIGIN,
        "production_forecasts_sha256": provenance["production_forecasts_sha256"],
        "confirmation_start_utc": cutoff.isoformat(),
        "confirmation_stop_utc_exclusive": frozen["provenance"]["stop_utc_exclusive"],
        "settlement_forecast": "Frozen day-ahead forecast plus the reconstructed pinned selector's final spread forecast.",
        "preconfirmation_hours_using_frozen_forecast": int((~available).sum()),
        "accuracy": accuracy,
        "trading_vs_frozen_policy": swaps,
        "trading_vs_actual_receipts": _against_receipts(swaps, reference, runs_dir),
    }
    _write_json(study_dir / "spread_transfer.json", report)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--study-dir", type=Path, required=True)
    parser.add_argument("--official", type=Path, required=True)
    parser.add_argument("--feeds", type=Path, required=True)
    args = parser.parse_args()
    evaluate_spread_transfer(args.study_dir, args.official, args.feeds)
