"""Score paired UTC calendar replays and export all national holiday associations.

Run from the checkout root with python-holidays 0.109 available and SF_SWARM_LIVE
pointing to a pinned live snapshot. Both panels are dev.
"""

import argparse
from calendar import day_name
from dataclasses import replace
from pathlib import Path

import holidays
import numpy as np
import pandas as pd
from scipy.stats import t as student_t

from sf_harness.ablate import run_ablation
from sf_harness.evaluator import run_evaluation
from sf_harness.problems.fuel_archive import FuelArchiveProblem
from sf_harness.problems.market import DA, TARGET, TIME, MarketProblem
from sf_harness.stats import newey_west_var, verdict_tag
from sf_harness.strategies.calendar_effects import CalendarV2RS, public_calendars
from sf_harness.strategies.wind_power import SolarV2RS

SPREAD = "spread_eur_mwh"
METRICS = {"da": DA, "rt": TARGET, "spread": SPREAD, "abs_spread": "abs_spread", "pnl": "pnl"}
HOLIDAY_TARGETS = ("da", "spread")
MIN_HOLIDAY_DAYS = 8


def daily_frame(test, output):
    test = test.assign(abs_spread=test[SPREAD].abs())
    daily = test.groupby(test[TIME].dt.normalize())[
        [DA, TARGET, SPREAD, "abs_spread"]
    ].mean()
    if list(daily.index.strftime("%Y-%m-%d")) != output.period_ids:
        raise ValueError("Calendar dates must align with scorer periods")
    return daily.assign(pnl=output.period_scores)


def holiday_effects(daily):
    """Partial Pearson r and EUR/MWh effects, conditional on weekday and year-month."""
    dates = daily.index
    calendars = public_calendars(int(dates.year.min()), int(dates.year.max())).loc[dates]
    w = pd.get_dummies(dates.day_of_week).to_numpy(dtype=float)
    m = pd.get_dummies(dates.strftime("%Y-%m")).to_numpy(dtype=float)
    q, _ = np.linalg.qr(np.column_stack((w, m[:, 1:])))
    y = daily[[METRICS[k] for k in HOLIDAY_TARGETS]].to_numpy()
    y = y - q @ (q.T @ y)
    patterns = {}
    rows = []
    for code, indicator in calendars.items():
        pattern = indicator.to_numpy()
        key = pattern.tobytes()
        representative = patterns.setdefault(key, len(patterns) + 1)
        count = int(pattern.sum())
        row = {"code": code, "pattern": representative, "holiday_days": count}
        if 0 < count < len(daily):
            x = pattern.astype(float) - q @ (q.T @ pattern)
            xx = x @ x
            if xx > 1e-12:
                for i, target in enumerate(HOLIDAY_TARGETS):
                    residual_outcome = y[:, i]
                    effect = (x @ residual_outcome) / xx
                    row[f"{target}_effect"] = effect
                    row[f"{target}_r"] = effect * np.linalg.norm(x) / np.linalg.norm(residual_outcome)
                    # Sparse calendars still get descriptive estimates.
                    if MIN_HOLIDAY_DAYS <= count <= len(daily) - MIN_HOLIDAY_DAYS:
                        variance, _ = newey_west_var(x * (residual_outcome - effect * x))
                        if variance > 0:
                            se = np.sqrt(len(x) * variance) / xx
                            row[f"{target}_p"] = 2 * student_t.sf(
                                abs(effect / se), df=len(x) - q.shape[1] - 1,
                            )
        rows.append(row)
    result = pd.DataFrame(rows)
    tests = result.drop_duplicates("pattern")[[f"{k}_p" for k in HOLIDAY_TARGETS]].count().sum()
    for target in HOLIDAY_TARGETS:
        result[f"{target}_p_adjusted"] = (result[f"{target}_p"] * tests).clip(upper=1)
    return result, int(tests)


class CalendarPanel(MarketProblem):
    def __init__(self, panel):
        super().__init__(f"calendar_{panel}", 20.0 if panel == "archive" else None)

    def load_split(self, zone):
        if self.historical_cap is None:
            split = super().load_split(zone)
        else:
            split = FuelArchiveProblem("fuel_market_archive_full").load_split(zone)
            joined = pd.concat([split.train_df, split.test_df], ignore_index=True)
            train = joined[TIME].dt.year < 2024
            split = replace(
                split, train_df=joined.loc[train].reset_index(drop=True),
                test_df=joined.loc[~train].reset_index(drop=True),
            )
        if not split.test_df["max_orders_per_side_per_product"].eq(1).all():
            raise ValueError("Calendar replay requires v2rs one-order limits")
        return split

    def score(self, split, y_pred):
        output = super().score(split, y_pred)
        daily = daily_frame(split.test_df, output)
        profile = daily.groupby(daily.index.day_of_week)
        for weekday, group in profile:
            day = day_name[weekday]
            output.extra_metrics[f"{day}.days"] = len(group)
            for label, column in METRICS.items():
                output.extra_metrics[f"{day}.{label}"] = float(group[column].mean())
        return replace(output, regimes=[day_name[d] for d in daily.index.day_of_week])


class CalendarProfile(CalendarPanel):
    """Emit results from scoring the baseline once, including the retrospective country screen."""

    def score(self, split, y_pred):
        output = super().score(split, y_pred)
        daily = daily_frame(split.test_df, output)
        countries, tests = holiday_effects(daily)
        output.extra_metrics.update(calendar_codes=len(countries), holiday_tests=tests)
        hourly = split.test_df.assign(
            weekday=split.test_df[TIME].dt.day_of_week,
            hour=split.test_df[TIME].dt.hour,
        )
        for (weekday, hour), group in hourly.groupby(["weekday", "hour"]):
            output.extra_metrics[f"{day_name[weekday]}.h{hour:02d}.spread"] = group[SPREAD].mean()
        for row in countries.to_dict("records"):
            code = row.pop("code")
            for metric, value in row.items():
                if pd.notna(value):
                    output.extra_metrics[f"country.{code}.{metric}"] = value
        return output


def export(summary, destination):
    destination.mkdir(parents=True, exist_ok=True)
    metrics = summary.extra_metrics
    prefix = summary.problem
    weekdays = pd.DataFrame({
        day: {k: metrics[f"{day}.{k}"] for k in ("days", *METRICS)} for day in day_name
    }).T.rename_axis("weekday")
    weekdays.to_csv(destination / f"{prefix}_weekdays.csv")
    hourly = pd.DataFrame({
        day: [metrics[f"{day}.h{hour:02d}.spread"] for hour in range(24)] for day in day_name
    }, index=pd.Index(range(24), name="UTC_hour"))
    hourly.to_csv(destination / f"{prefix}_hourly_spread.csv")
    country_rows = {}
    for key, value in metrics.items():
        if key.startswith("country."):
            _, code, metric = key.split(".")
            country_rows.setdefault(code, {})[metric] = value
    countries = pd.DataFrame.from_dict(country_rows, orient="index").rename_axis("code")
    representatives = countries.reset_index().groupby("pattern")["code"].min()
    countries["pattern"] = countries["pattern"].map(representatives)
    countries.to_csv(destination / f"{prefix}_holidays.csv")
    print(f"{summary.run_id} | {summary.n_periods} days | {summary.period_ids[0]} to {summary.period_ids[-1]}")
    print(weekdays.round(2).to_string())
    print(f"python-holidays {holidays.__version__}: {metrics['calendar_codes']} codes, {metrics['holiday_tests']} tests")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("panel", choices=("archive", "live"))
    parser.add_argument("--output", type=Path, default=Path("research/calendar"))
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--ablate", action="store_true")
    modes.add_argument("--profile-only", action="store_true")
    modes.add_argument("--flag", choices=("seven_days", "world_holidays"))
    parser.add_argument("--baseline", help="Run ID for confirming one flagged variant")
    args = parser.parse_args()
    if args.baseline and (args.ablate or args.profile_only):
        parser.error("--baseline applies to a single model evaluation")
    slug = {"seven_days": "calendar-seven-day", "world_holidays": "calendar-world-holiday-load"}
    if args.ablate:
        print(run_ablation(
            CalendarPanel(args.panel), CalendarV2RS(), flags=list(slug),
        ))
        return
    baseline = args.baseline
    if baseline is None:
        control, _ = run_evaluation(CalendarProfile(args.panel), SolarV2RS(), note="calendar-country-holidays")
        baseline = control.run_id
        if args.flag is None:
            export(control, args.output)
        if args.profile_only:
            return
    candidate, _ = run_evaluation(
        CalendarPanel(args.panel), CalendarV2RS(), baseline_run_id=baseline,
        params={} if args.flag is None else {args.flag: True},
        note="calendar-parity" if args.flag is None else slug[args.flag],
    )
    g = candidate.gate
    tag = verdict_tag(g)
    status = "IDENTICAL" if g["identical"] else ("PASS" if g["passed"] else "FAIL")
    print(f"{candidate.run_id} vs {baseline} | causal-ok={candidate.causality_checked}")
    print(
        f"GATE[dev]: {status} | raw_Δ={g['raw_delta']:+.4f} | trimmed_Δ={g['trimmed_delta']:+.4f} "
        f"| boot_p5={g['bootstrap_p5']:+.4f} | risk_adj_Δ={g['risk_adj_gain']:+.4f}"
    )
    print(
        f"VERDICT: t={g['t_stat']:.2f} vs req={g['z_required']:.2f} "
        f"| shrink_Δ={g['shrink_delta']:+.4f} (tried #{g['n_tried']}) | MDE={g['mde']:.4f} {tag}"
    )


if __name__ == "__main__":
    main()
