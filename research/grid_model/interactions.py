"""Confirmation-window solar displacement and low-price band sensitivity."""

import argparse
from dataclasses import replace
import json
from pathlib import Path

import numpy as np
import pandas as pd

from research.grid_model.component_evals import (
    _ComponentProblem, _TIME_COL, _cutoff, _evidence, _validate_hours,
)
from research.grid_model.panel import NUCLEAR_CEILING, curves_for_day
from sf_harness.evaluator import run_evaluation
from sf_harness.strategies.grid_fit import TARGET_HATS, counterfactual_component, predict_component


_TARGET = "fossil_cleared_mw"
_UPSTREAM = ("demand_mw", "solar_mw", "wind_mw", "nuclear_offer_mw", "other_thermal_mw")
_BANDS = (15, NUCLEAR_CEILING, 25)
_SOLAR_MW = 1.0


def _alternative_fossil_labels(x, feeds):
    labels = {band: np.zeros(len(x)) for band in _BANDS if band != NUCLEAR_CEILING}
    for i in range(0, len(x), 24):
        curves = curves_for_day(feeds, x.index[i])
        day_prices = x["da"].iloc[i:i + 24]
        for hour, ((price, supply, _), da) in enumerate(zip(curves, day_prices, strict=True)):
            eligible = price <= round(da, 4)
            asks = np.diff(supply, prepend=0.0)
            for band, values in labels.items():
                values[i + hour] = asks[eligible & (price > band)].sum()
    return labels


def _band_panel(x, band, alternative_fossil):
    if band == NUCLEAR_CEILING:
        return x
    frame = x.copy()
    nuclear = frame[f"nuclear_offer{band}_mw"]
    other = frame["thermal_available_mw"] - nuclear
    frame["nuclear_offer_mw"] = nuclear
    frame["other_thermal_mw"] = other.where(other >= 0)
    frame["nuclear_offer_oob"] = other < 0
    frame[_TARGET] = alternative_fossil[band]
    return frame


class _SolarDisplacementStrategy:
    DEFAULTS = {"solar_displacement": False}

    def __init__(self, name, frozen_groups):
        self.name = name
        self._upstream_groups = {target: tuple(frozen_groups[target]) for target in _UPSTREAM}
        # The system-balance block embeds solar. Keep separately frozen fuel
        # and tape inputs in both fits while isolating the two explicit terms.
        self._controls = (
            "solar_controls",
            *(group for group in frozen_groups[_TARGET] if group in ("fuel_and_outages", "auction_memory")),
        )

    def fit_predict(self, split, params):
        frame = pd.concat([split.train_df, split.test_df]).drop(columns=_TIME_COL)
        groups = list(self._controls)
        if params["solar_displacement"]:
            groups.append("solar_displacement")
        for target, upstream in self._upstream_groups.items():
            frame[TARGET_HATS[target]] = predict_component(frame, target, upstream)

        solar = frame["solar_hat"]
        increment = np.where((solar > 0) & (solar + _SOLAR_MW <= frame["solar_installed_mw"]), _SOLAR_MW, 0.0)
        query = frame.assign(solar_hat=solar + increment)
        nominal = predict_component(frame, _TARGET, groups)
        changed = counterfactual_component(frame, _TARGET, groups, query)
        residual = frame["demand_hat"] - solar - frame["wind_hat"] - frame["nuclear_hat"]
        return np.column_stack((nominal, nominal - changed, increment, residual))[len(split.train_df):]


def _record_regime(metrics, name, tested, displacement, increment, observed):
    metrics[f"{name}_hours"] = int(tested.sum())
    if tested.any():
        metrics[f"{name}_fossil_displaced_mw_per_mw"] = float(
            displacement[tested].sum() / increment[tested].sum()
        )
        metrics[f"{name}_observed_gross_eligible_fossil_mw"] = float(observed[tested].mean())


class _SolarDisplacementProblem(_ComponentProblem):
    def score(self, split, y_pred):
        prediction, displacement, increment, residual = y_pred.T
        result = super().score(split, prediction)
        observed = split.test_df[_TARGET].to_numpy(dtype=float)
        tested = (increment > 0) & np.isfinite(observed)
        metrics = {
            "nuclear_band_above_available_hours": int(split.test_df["nuclear_offer_oob"].sum()),
        }
        masks = {
            "daylight": tested,
            "positive_residual": tested & (residual > increment),
            "nonpositive_residual": tested & (residual <= 0),
            "crossing_zero_residual": tested & (residual > 0) & (residual <= increment),
        }
        for name, mask in masks.items():
            _record_regime(metrics, name, mask, displacement, increment, observed)
        return replace(result, extra_metrics=metrics)


def evaluate_interactions(
    x: pd.DataFrame, feeds: Path, selection_days: int, frozen_groups: dict[str, list[str]],
    outdir: Path, runs_dir: Path | None = None,
) -> dict:
    """Measure incremental solar forecast value and a fixed-fit local intervention.

    The three bands each define both the nuclear offer target and the minimum
    price for the gross DA-eligible fossil proxy. They contain anonymous orders,
    including teammates and competitors, and do not identify actual fuel burn.
    The intervention keeps every other input and each origin's fit fixed.
    """
    _validate_hours(x)
    cutoff = _cutoff(x, selection_days)
    prior = x.index < cutoff
    if not prior.any() or prior.all():
        raise ValueError("Interaction confirmation requires prior and later delivery days.")
    alternative_fossil = _alternative_fossil_labels(x, feeds)
    report = {
        "confirmation_start_utc": cutoff.isoformat(),
        "confirmation_stop_utc_exclusive": (x.index[-1] + pd.Timedelta(hours=1)).isoformat(),
        "solar_increment_mw": _SOLAR_MW,
        "bands_eur_mwh": {},
    }
    for band in _BANDS:
        frame = _band_panel(x, band, alternative_fossil)
        phase = f"solar_band_{band}_confirmation"
        problem = _SolarDisplacementProblem(frame.loc[prior], frame.loc[~prior], _TARGET, phase, 0.05 / len(_BANDS))
        baseline = _SolarDisplacementStrategy(f"{phase}_controls", frozen_groups)
        run_options = dict(runs_dir=runs_dir, check_causality=True, note=f"grid-interactions:{phase}")
        control, _ = run_evaluation(problem, baseline, **run_options)
        plus_solar = _SolarDisplacementStrategy(f"{phase}_plus_solar", frozen_groups)
        candidate, _ = run_evaluation(
            problem, plus_solar, params={"solar_displacement": True}, baseline_run_id=control.run_id, **run_options,
        )
        report["bands_eur_mwh"][str(band)] = {
            "controls_only": dict(_evidence(control), intervention=control.extra_metrics),
            "controls_plus_solar": dict(_evidence(candidate), intervention=candidate.extra_metrics),
        }

    outdir.mkdir(parents=True, exist_ok=True)
    (outdir / "solar_displacement.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n",
                                                    encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--study-dir", type=Path, required=True)
    parser.add_argument("--feeds", type=Path, required=True)
    args = parser.parse_args()
    frozen = json.loads((args.study_dir / "frozen.json").read_text(encoding="utf-8"))
    evaluate_interactions(
        pd.read_parquet(args.study_dir / "panel.parquet"), args.feeds,
        frozen["selection_days"], frozen["groups"], args.study_dir,
        Path(frozen["provenance"]["runs_dir"]),
    )
