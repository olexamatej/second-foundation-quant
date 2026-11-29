"""Zero-team archive sign check for the fixed summer solar-bias leg."""

import argparse
from hashlib import sha256
from pathlib import Path

import numpy as np
import pandas as pd

from bot.impact import clear_with_order
from research.summer_solar.bias import volume_signal
from research.summer_solar.evaluate import INPUTS, _index
from research.summer_solar.forecast import TARGET
from sf_harness.core import DatasetSplit, EvaluationOutput, compute_data_fingerprint
from sf_harness.evaluator import run_evaluation

SETTLEMENT = "realised_price_eur_mwh"
TIME = "__delivery_utc__"


class ArchiveOrders:
    name = "summer_solar_archive_bias"
    DEFAULTS = {"bias": False, "anomaly": False}

    def __init__(self, anomaly=False):
        if anomaly:
            self.name = f"{self.name}_anomaly"

    def fit_predict(self, split, params):
        if params["bias"] or params["anomaly"]:
            tape = pd.concat([split.train_df, split.test_df])
            return volume_signal(tape, params["bias"], params["anomaly"])[len(split.train_df):]
        return np.zeros(len(split.test_df))


class ArchiveReplay:
    name = "summer_solar_archive_bias"
    metric_name = "daily_pnl_eur"
    higher_is_better = True

    def __init__(self, archive, start, stop):
        fields = ["delivery_utc", *INPUTS, TARGET, SETTLEMENT]
        files = sorted((archive / "prices_hourly").glob("*.parquet"))
        self.frame = _index(pd.concat([pd.read_parquet(file, columns=fields) for file in files]))
        self.frame[TIME] = self.frame.index
        self.train = self.frame.loc[self.frame.index < start]
        test = self.frame.loc[(self.frame.index >= start) & (self.frame.index < stop)]
        self.test = test.groupby(test.index.normalize()).filter(
            lambda day: len(day) == 24 and day[SETTLEMENT].notna().all())
        self.curves = {}
        digest = sha256()
        fields = ["delivery_utc", "price_eur_mwh", "cumulative_supply_mw", "cumulative_demand_mw"]
        for file in sorted((archive / "day_ahead_curves").glob("*.parquet")):
            if not start[:7] <= file.stem <= stop[:7] or int(file.stem[5:7]) not in range(4, 10):
                continue
            data = _index(pd.read_parquet(file, columns=fields))
            for hour, rows in data.groupby(level=0):
                curve = rows.sort_values(fields[1])[fields[1:]].to_numpy(float).T.copy()
                self.curves[hour] = curve
                digest.update(curve.tobytes())
        self.curves_digest = digest.hexdigest()

    def load_split(self, zone):
        if zone != "dev":
            raise ValueError("The archive bias sign check uses the dev zone")
        return DatasetSplit(zone, self.train, self.test, TARGET, TIME, INPUTS, 24)

    def score(self, split, orders):
        rows = split.test_df.assign(order=orders)
        rows = rows.loc[rows.index.month.isin(range(4, 10))]
        outcomes, stamps, hourly = [], [], []
        for day, daily in rows.groupby(rows.index.normalize()):
            if any(hour not in self.curves for hour in daily.index):
                continue
            cash = []
            for hour, settlement, order in zip(daily.index, daily[SETTLEMENT], daily.order, strict=True):
                if abs(order) < 0.001:
                    cash.append(0.0)
                    continue
                direction = 1 if order > 0 else -1
                price, filled = clear_with_order(*self.curves[hour], "buy" if direction == 1 else "sell",
                                                 abs(order), 1200 if direction == 1 else -500)
                cash.append(filled * (direction * (settlement - price) - 0.02 * filled) if filled else 0.0)
            hourly.extend(cash)
            stamps.extend(daily.index.strftime("%Y-%m-%dT%H:%M:%SZ"))
            outcomes.append((str(day.date()), sum(cash)))
        ids, scores = zip(*outcomes, strict=True)
        fingerprint = compute_data_fingerprint(self.name, split.zone, list(ids),
                                               split.test_df[SETTLEMENT].to_numpy(),
                                               {"curve_sha256": self.curves_digest})
        return EvaluationOutput(self.metric_name, True, list(ids), np.asarray(scores), fingerprint,
                                timestamps=stamps, hourly_results={"pnl_eur": hourly})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--runs-dir", type=Path, required=True)
    parser.add_argument("--anomaly", action="store_true")
    args = parser.parse_args()
    archives = sorted(path.parent for path in args.archive.glob("*/prices_hourly"))
    if len(archives) != 1:
        raise ValueError("Expected one canonical market archive")
    problem = ArchiveReplay(archives[0], "2023-07-01", "2024-12-31")
    strategy = ArchiveOrders(args.anomaly)
    base, _ = run_evaluation(problem, strategy, runs_dir=args.runs_dir, note="summer-solar:archive-no-orders")
    result, _ = run_evaluation(problem, strategy, params={"bias": True, "anomaly": args.anomaly},
                               baseline_run_id=base.run_id,
                               runs_dir=args.runs_dir, note="summer-solar:archive-bias")
    print(f"RUN {result.run_id} vs {base.run_id} | days={result.n_periods}"
          f" | mean={result.mean_score:+.2f} EUR/day | paired t={result.gate['t_stat']:+.2f}")


if __name__ == "__main__":
    main()
