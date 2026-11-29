"""Evaluate the pre-registered summer solar screen on the VM market index."""

import argparse
from contextlib import closing
from dataclasses import replace
import json
from pathlib import Path
import sqlite3

import numpy as np
import pandas as pd

from research.grid_model.component_evals import _ComponentProblem
from research.summer_solar.forecast import CAPACITY, FORECASTS, TARGET, SummerSolar
from sf_harness.ablate import run_ablation
from sf_harness.evaluator import run_evaluation
from sf_harness.stats import verdict_tag

INPUTS = [*FORECASTS, CAPACITY]
WINDOWS = {
    "development": ("2025-04-01", "2026-10-01"),
    "archive": ("2023-04-01", "2024-10-01"),
    **{str(year): (f"{year}-04-01", f"{year}-10-01") for year in range(2023, 2028)},
    "late_2027": ("2027-07-01", "2027-10-01"),
}


def _index(frame):
    return frame.set_index(pd.to_datetime(frame.pop("delivery_utc"), utc=True, format="mixed")).sort_index()


def load_archive(path):
    fields = ["delivery_utc", *INPUTS, TARGET]
    files = sorted(path.glob("*/prices_hourly/*.parquet"))
    if not files:
        raise ValueError(f"No archive price files in {path}")
    return _index(pd.concat([pd.read_parquet(file, columns=fields) for file in files]))


def load_live(path, stop="2027-10-01"):
    rows = []
    with closing(sqlite3.connect(f"{path.absolute().as_uri()}?mode=ro", uri=True)) as db:
        releases = db.execute("""
            SELECT r.delivery_day, r.payload_json
            FROM releases r
            WHERE r.delivery_day >= '2025-01-01' AND r.delivery_day < ?
              AND r.available AND r.complete AND r.voided_by IS NULL
              AND r.history_revision = 0
            ORDER BY r.delivery_day, r.id DESC
        """, (stop,))
        first_day = None
        for day, payload in releases:
            if day == first_day:
                continue
            first_day = day
            release = json.loads(payload)
            outlook = {row["delivery_utc"]: row for row in release.get("outlook") or []}
            for actual in release.get("realised_fundamentals") or []:
                stamp = actual["delivery_start"]
                if not actual["realised_available"] or stamp not in outlook:
                    continue
                rows.append({"delivery_utc": stamp, TARGET: actual[TARGET],
                             **{key: outlook[stamp].get(key) for key in INPUTS}})
    return _index(pd.DataFrame(rows))


def problem_for(frame, window, bounds=None):
    start, stop = (pd.Timestamp(value, tz="UTC") for value in (bounds or WINDOWS[window]))
    frame = frame.loc[~frame.index.duplicated(keep=False)].copy()
    finite = np.isfinite(frame[[*INPUTS, TARGET]].to_numpy(float)).all(axis=1)
    frame = frame.loc[finite & (frame[CAPACITY] > 0)]
    full_day = frame.groupby(frame.index.normalize())[TARGET].transform("size") == 24
    frame = frame.loc[full_day]
    train = frame.loc[frame.index < start]
    # Include the intervening shoulder and winter dates as a causal training
    # source. They are excluded from scoring by the problem's season mask.
    test = frame.loc[(frame.index >= start) & (frame.index < stop)]
    return SummerProblem(train, test, TARGET, window, 0.05)


class SummerProblem(_ComponentProblem):
    def __init__(self, *args):
        super().__init__(*args)
        self._known = INPUTS
        self.name = self.name.replace("grid_component_solar_mw_", "summer_solar_")

    def score(self, split, predictions):
        summer = split.test_df.index.month.isin(range(4, 10))
        scores = super().score(replace(split, test_df=split.test_df.loc[summer]), predictions[summer])
        scores.regimes = [period[:7] for period in scores.period_ids]
        return scores


def report(summary):
    print(f"RUN {summary.run_id} | {summary.problem} | daily MAE={-summary.mean_score:.3f}"
          f" | days={summary.n_periods} | causal={summary.causality_checked}")
    if summary.gate is not None:
        gate = summary.gate
        print(f"GATE[dev]: {'PASS' if gate['passed'] else 'FAIL'} | {verdict_tag(gate)}"
              f" | raw_Δ={gate['raw_delta']:+.4f} | trimmed_Δ={gate['trimmed_delta']:+.4f}"
              f" | boot_p5={gate['bootstrap_p5']:+.4f} | risk_adj_Δ={gate['risk_adj_gain']:+.4f}")
        print(f"VERDICT: t={gate['t_stat']:.2f} vs req={gate['z_required']:.2f}"
              f" | shrink_Δ={gate['shrink_delta']:+.4f} (tried #{gate['n_tried']}) | MDE={gate['mde']:.4f}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--runs-dir", type=Path, required=True)
    parser.add_argument("--flag", choices=SummerSolar.DEFAULTS)
    parser.add_argument("--development-only", action="store_true")
    parser.add_argument("--fresh-stop", help="Exclusive UTC cutoff for a frozen 2028 forecast check")
    args = parser.parse_args()
    strategy = SummerSolar()
    if args.fresh_stop:
        if not "2028-04-01" < args.fresh_stop <= "2028-10-01":
            parser.error("Fresh stop must be after April 1 and by October 1, 2028")
        problem = problem_for(load_live(args.database, args.fresh_stop), "fresh_2028",
                              ("2028-04-01", args.fresh_stop))
        base, _ = run_evaluation(problem, strategy, runs_dir=args.runs_dir, note="summer-solar:fresh-mean")
        report(base)
        flag = args.flag or "reliability"
        candidate, _ = run_evaluation(problem, strategy, params={flag: True}, runs_dir=args.runs_dir,
                                      baseline_run_id=base.run_id, note=f"summer-solar:fresh-{flag}")
        report(candidate)
        return

    live = load_live(args.database)
    if args.flag is None:
        print(run_ablation(problem_for(live, "development"), strategy, runs_dir=args.runs_dir))
        return

    windows = ("development",) if args.development_only else WINDOWS
    archive = None if args.development_only else load_archive(args.archive)
    for window in windows:
        frame = archive if window in {"archive", "2023", "2024"} else live
        problem = problem_for(frame, window)
        base, _ = run_evaluation(problem, strategy, runs_dir=args.runs_dir, note="summer-solar:mean")
        report(base)
        if window == "development":
            same, _ = run_evaluation(problem, strategy, runs_dir=args.runs_dir,
                                     baseline_run_id=base.run_id, note="summer-solar:parity")
            report(same)
        candidate, _ = run_evaluation(problem, strategy, params={args.flag: True}, runs_dir=args.runs_dir,
                                      baseline_run_id=base.run_id, note=f"summer-solar:{args.flag}")
        report(candidate)


if __name__ == "__main__":
    main()
