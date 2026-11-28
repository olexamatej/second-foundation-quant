"""Attribute the archived residual-load correction to forecast stages and order changes."""

from dataclasses import replace

import numpy as np
import pandas as pd

from bot import _v2_core as v2, _v2r_core as v2r, strategy_v2
from research.scripts.thermal_dispatch_eval import EVENING, MIDDAY, HourlyResidualBias
from sf_harness import cli, problems
from sf_harness.problems.market import TIME, MarketProblem
from sf_harness.strategies.v2rb_replay import SPREAD

PANEL = "residual_bias_attribution"
STAGES = ("v2", "previous_morning", "drift", "residual_offset")


class ResidualBiasAttribution(HourlyResidualBias):
    name = "residual_bias_attribution"

    def fit_predict(self, split, params):
        self.forecasts = {}
        control = super().fit_predict(split, params | {"hourly_bias": False})
        candidate = super().fit_predict(split, params | {"hourly_bias": True})
        forecast = np.array([self.forecasts[stamp] for stamp in split.test_df[TIME]])
        n = len(forecast)
        return np.column_stack((forecast, control.reshape(n, -1), candidate.reshape(n, -1)))

    def adjust_spread(self, split, params, day, spread, cutoff, extras):
        if not params["hourly_bias"]:
            return spread
        model = v2r.fitted(cutoff, extras, strategy_v2.LAM)
        raw, _ = v2.predict(model["base"], day)
        morning = raw + v2r.overlay(model, day[list(v2r.LAG1_COLS)].to_numpy())
        corrected = super().adjust_spread(split, params, day, spread, cutoff, extras)
        self.forecasts.update(zip(day[TIME], zip(raw, morning, spread, corrected - spread)))
        return corrected


class BiasAttributionProblem(MarketProblem):
    def score(self, split, predictions):
        rows = split.test_df
        forecast = pd.DataFrame(predictions[:, :len(STAGES)], columns=STAGES)
        base, candidate = [
            book.reshape(len(rows), -1, 2)
            for book in np.split(predictions[:, len(STAGES):], 2, axis=1)
        ]
        base_score = super().score(split, base)
        candidate_score = super().score(split, candidate)
        extras = self.forecast_metrics(rows, forecast)
        extras.update(self.order_metrics(split, base, candidate, base_score, candidate_score))
        return replace(candidate_score, extra_metrics=candidate_score.extra_metrics | extras)

    @staticmethod
    def forecast_metrics(rows, forecast):
        active = rows[TIME].dt.hour.isin([*MIDDAY, *EVENING])
        actual = rows.loc[active, SPREAD].to_numpy()
        offset = forecast.loc[active, "residual_offset"].to_numpy()
        result = {}
        for name in STAGES[:-1]:
            predicted = forecast.loc[active, name].to_numpy()
            error = predicted - actual
            result[f"{name}_MAE"] = float(np.abs(error).mean())
            result[f"{name}_MAE_with_offset"] = float(np.abs(error + offset).mean())
            result[f"{name}_bias"] = float(error.mean())
            result[f"{name}_bias_with_offset"] = float((error + offset).mean())
        prior = forecast.loc[active, "drift"] - forecast.loc[active, "v2"]
        result["corr_existing_adjustments_vs_residual_offset"] = float(np.corrcoef(prior, offset)[0, 1])
        result["corr_residual_offset_vs_needed_move"] = float(
            np.corrcoef(offset, actual - forecast.loc[active, "drift"])[0, 1]
        )
        return result

    def order_metrics(self, split, base, candidate, base_score, candidate_score):
        a = np.sign(base[:, :, 1].sum(axis=1))
        b = np.sign(candidate[:, :, 1].sum(axis=1))
        changed = np.any(base != candidate, axis=(1, 2))
        categories = {
            "side_flip": changed & (a * b < 0),
            "same_side": changed & (a * b > 0),
            "added_or_removed": changed & (a * b == 0),
        }
        result = {
            "control_daily_PnL": float(base_score.period_scores.mean()),
            "delta_daily_PnL": float((candidate_score.period_scores - base_score.period_scores).mean()),
        }
        for label, mask in categories.items():
            a_book = np.where(mask[:, None, None], base, 0)
            b_book = np.where(mask[:, None, None], candidate, 0)
            a_pnl = super().score(split, a_book).period_scores
            b_pnl = super().score(split, b_book).period_scores
            result[f"{label}_hours"] = float(mask.sum())
            result[f"{label}_PnL_delta_per_day"] = float((b_pnl - a_pnl).mean())
        attribution = sum(result[f"{label}_PnL_delta_per_day"] for label in categories)
        if not np.isclose(attribution, result["delta_daily_PnL"]):
            raise ValueError("Order categories do not reconcile with the total PnL change")
        return result


if __name__ == "__main__":
    fallback = cli.get_problem
    problems.MARKET_CAPS[PANEL] = 20.0
    cli.get_problem = lambda name: BiasAttributionProblem(name, 20.0) if name == PANEL else fallback(name)
    raise SystemExit(cli.main())
