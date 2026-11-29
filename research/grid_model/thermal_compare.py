"""Compare the two models on total available thermal MW, their common physical target."""

import argparse
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd

from research.grid_model.component_evals import _ComponentProblem, _evidence
from research.grid_model.panel import _read
from research.grid_model.study import _write_json
from research.grid_model import transfer
from sf_harness.evaluator import run_evaluation


class ThermalAvailability:
    name = "grid_total_thermal"
    DEFAULTS = {"production_forecast": False}

    def fit_predict(self, split, params):
        field = "production_total" if params["production_forecast"] else "clean_total"
        return split.test_df[field].to_numpy()


def compare(out, official, feeds, archive, repo, runs):
    frame = pd.read_parquet(out / "clean_predictions.parquet")
    recorded = pd.read_parquet(out / "absolute_production_forecasts.parquet")
    start = pd.Timestamp("2026-08-28", tz="UTC")
    forecast = []
    modules, _ = transfer._source_modules(repo)
    core, v1, v2 = (modules[k] for k in ("_v2_core", "_v1_core", "strategy_v2"))
    transfer._verified_archive(archive, frame.gate_utc.iloc[0])
    notices = transfer._notice_source(feeds)
    with patch.object(core, "_archive", lambda: archive):
        history = core.history_frame()
        historical = pd.DataFrame({"delivery_utc":history.index, "da":history.day_ahead_price_eur_mwh.to_numpy(),
                                   "spread":history.spread_eur_mwh.to_numpy()}).dropna()
        live = pd.DataFrame({"delivery_utc":frame.index,"da":frame.da.to_numpy(),
                             "spread":(frame.settlement - frame.da).to_numpy()})
        for day, rows in frame.loc[start:].groupby(frame.loc[start:].index.normalize()):
            brief = _read(official / f"{day.date()}.json.gz")["brief"].copy()
            gate = pd.Timestamp(brief["simulated_gate_at"])
            brief["products"] = rows.index.tolist()
            brief["_forecasts"] = transfer._feed_rows(feeds / f"{day.date()}-forecasts.json.gz", "create_date_utc", gate)
            brief["_notices"] = notices(day, gate)
            mature = live.loc[live.delivery_utc + pd.Timedelta(hours=1) <= gate]
            view = v2.day_frame(brief, pd.concat([historical, mature], ignore_index=True))
            for name, values in transfer._actual_mw(modules, view, gate).items():
                np.testing.assert_allclose(values, recorded.loc[rows.index, name], rtol=1e-10, atol=1e-7)
            extras = all(k in view and view[k].notna().all() for k in core.EXTRA_COLS)
            model = core.fitted(min(gate.value, int(core.training_arrays()["t"].max()) + 1), extras, v2.LAM)
            included = [k for k in core.EXTRA_COLS if k in model["I_names"]]
            X = core.imbalance_features(core.with_da_view(view), included)[model["I_names"]].to_numpy()
            imbalance = v1.ridge_predict(model["imb"][list(core.TARGETS).index("thermal")], X)
            forecast.extend(view.thermal_announced_mw.to_numpy() + 1000 * imbalance)
    test = frame.loc[start:].copy()
    test["clean_total"] = test.nuclear_hat + test.other_thermal_hat
    test["production_total"] = forecast
    problem = _ComponentProblem(test.iloc[:0], test, "thermal_available_mw", "fresh_total_thermal", 0.05)
    problem._known.extend(["clean_total", "production_total"])
    policy = ThermalAvailability()
    base, _ = run_evaluation(problem, policy, runs_dir=runs, check_causality=True)
    prod, _ = run_evaluation(problem, policy, params={"production_forecast":True}, baseline_run_id=base.run_id,
                             runs_dir=runs, check_causality=True)
    _write_json(out / "thermal_compare.json", {"clean":_evidence(base), "production":_evidence(prod),
        "target":"official total available thermal MW", "clean_forecast":"nuclear offer proxy + predicted remaining thermal availability",
        "production_forecast":"announced thermal MW + pinned thermal imbalance ridge prediction",
        "reconstruction_check":"all three other physical predictions match the pinned tape at every tested gate"})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("out","official","feeds","archive","repo","runs"):
        parser.add_argument("--"+name, type=Path, required=True)
    compare(**vars(parser.parse_args()))
