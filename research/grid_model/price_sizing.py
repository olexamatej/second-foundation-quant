"""Size archived orders using the clean spread conditional on simulating a fill."""

from __future__ import annotations

import argparse
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

from research.grid_model import trading
from research.grid_model.execution import _VOLUME_TICKS
from research.grid_model.extension_eval import _pnl_evidence
from research.grid_model.spread_veto import _ActualBookReplay, _actual_actions, _actual_orders, _evidence, _sources
from research.grid_model.study import _write_json
from research.grid_model.upgrade_execution import _paired, _window_stats
from sf_harness.evaluator import run_evaluation


_HOURS = trading._HOURS
_DAY = pd.Timedelta(days=1)
_MIN_ORDER = "minimum_order_volume_mw"
_CAP = 180.0


def _frozen_history(frame: pd.DataFrame) -> tuple[pd.DatetimeIndex, np.ndarray]:
    """Form paired auction and settlement errors from whole 180 MW UTC days."""
    forecast = frame[["da_hat", "settlement_hat"]].to_numpy(dtype=float)
    actual = frame[["da", "settlement"]].to_numpy(dtype=float)
    errors = actual - forecast
    caps = frame[["buy_cap", "sell_cap"]].to_numpy(dtype=float)
    days, blocks = [], []
    for day, rows in frame.groupby(frame.index.normalize(), sort=True).indices.items():
        if (len(rows) == _HOURS and np.array_equal(frame.index[rows].hour, np.arange(_HOURS)) and
                np.isfinite(errors[rows]).all() and np.equal(caps[rows], _CAP).all()):
            days.append(day)
            blocks.append(errors[rows])
    return pd.DatetimeIndex(days, tz="UTC"), np.asarray(blocks, dtype=float).reshape(-1, _HOURS, 2)


def size_product_orders(orders: np.ndarray, paired_errors: np.ndarray, *, clean_da: float, clean_settlement: float,
                        buy_cap: float, sell_cap: float, minimum_mw: float = 1 / _VOLUME_TICKS,
                        payoff_weighted: bool = False) -> np.ndarray:
    """Resize native [side (+1 buy/-1 sell), EUR/MWh, MW] rows from mature [DA, RT] errors."""
    plan = np.array(orders, dtype=float, copy=True)
    errors = np.asarray(paired_errors, dtype=float)
    if plan.ndim != 2 or plan.shape[1] != 3 or errors.ndim != 2 or errors.shape[1] != 2:
        raise ValueError("Expected three order columns and two paired forecast-error columns.")
    if len(errors) == 0:
        return plan
    market = errors + (clean_da, clean_settlement)
    spreads = market[:, 1] - market[:, 0]
    for side, cap in ((1, buy_cap), (-1, sell_cap)):
        active = (plan[:, 0] == side) & (plan[:, 2] > 0)
        if not active.any():
            continue
        limits = plan[active, 1]
        fills = side * (limits[:, None] - market[:, 0]) >= 0
        count = fills.sum(axis=1)
        payoff = side * spreads
        if payoff_weighted:
            absolute = fills @ np.abs(payoff)
            neutral = np.divide(absolute, count, out=np.zeros_like(absolute), where=count > 0)
            denominator = absolute + neutral
            adjustment = np.divide(fills @ payoff, denominator, out=np.zeros_like(absolute), where=denominator > 0)
            factors = 1 + adjustment
        else:
            wins = fills @ ((payoff > 0).astype(float) + 0.5 * (payoff == 0))
            factors = 2 * (wins + 0.5) / (count + 1)
        original = plan[active, 2]
        proposed = original * factors
        if proposed.sum() > cap:
            proposed *= cap / proposed.sum()
        if not np.array_equal(proposed, original):
            rounded = np.floor(proposed * _VOLUME_TICKS + 1e-9) / _VOLUME_TICKS
            plan[active, 2] = np.where(rounded >= minimum_mw, rounded, 0)
    return plan


class _ConditionalSizing:
    name = "grid_actual_books_clean_fill_conditioned_sizing"
    DEFAULTS = {"conditional_sizing": False, "payoff_weighted_sizing": False}

    def __init__(self, fields: list[str]) -> None:
        self.fields = fields

    def fit_predict(self, split, params) -> np.ndarray:
        gate = split.test_df
        book = gate[self.fields].to_numpy(dtype=float, copy=True).reshape(len(gate), -1, 3)
        payoff_weighted = params["payoff_weighted_sizing"]
        if not (params["conditional_sizing"] or payoff_weighted):
            return book

        days, error_blocks = _frozen_history(pd.concat([split.train_df, gate]))
        for position in np.flatnonzero((book[:, :, 2] > 0).any(axis=1)):
            product = gate.index[position]
            row = gate.iloc[position]
            stamp = row["gate_utc"]
            auction_hat, settlement_hat = row["da_hat"], row["settlement_hat"]
            if pd.isna(stamp) or not np.isfinite([auction_hat, settlement_hat]).all():
                continue
            last_day = min(product.normalize() - 2 * _DAY, stamp.normalize() - _DAY)
            count = int(days.searchsorted(last_day, side="right"))
            if count == 0:
                continue
            book[position] = size_product_orders(
                book[position], error_blocks[:count, product.hour], clean_da=auction_hat, clean_settlement=settlement_hat,
                buy_cap=row["buy_cap"], sell_cap=row["sell_cap"], minimum_mw=row[_MIN_ORDER], payoff_weighted=payoff_weighted,
            )
        return book


class _SizingReplay(_ActualBookReplay):
    def __init__(self, *args, fields: list[str], windows: dict, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.fields, self.windows = fields, windows

    def load_split(self, zone):
        split = super().load_split(zone)
        return replace(split, feature_cols=[*split.feature_cols, _MIN_ORDER])

    def score(self, split, predictions):
        result = super().score(split, predictions)
        paired_hours = split.test_df.index.normalize().isin(self._replays)
        native = split.test_df[self.fields].to_numpy(dtype=float).reshape(len(split.test_df), -1, 3)[paired_hours, :, 2]
        sizes = predictions[paired_hours, :, 2]
        delta = np.rint((sizes - native) * _VOLUME_TICKS).astype(np.int64)
        old_fills = np.concatenate([self._replays[day].actual_mwh for day in self._replays])
        fill_delta = np.asarray(result.hourly_results["filled_mwh"]) - old_fills
        series = {
            "resized_orders": (delta != 0).sum(axis=1), "larger_orders": (delta > 0).sum(axis=1),
            "smaller_orders": (delta < 0).sum(axis=1), "removed_orders": ((delta < 0) & (sizes == 0)).sum(axis=1),
            "native_orders": (native > 0).sum(axis=1),
            "hours_with_resized_orders": (delta != 0).any(axis=1),
            "hours_with_changed_net_fill": np.abs(fill_delta) > 1e-8,
        }
        dates = split.test_df.index[paired_hours]
        for name, (start, stop) in self.windows.items():
            within = (dates >= start) & (dates < stop)
            for key, values in series.items():
                result.extra_metrics[f"{name}_{key}"] = int(values[within].sum())
        return result


def _trimmed_window(gains: pd.Series) -> dict:
    ordered = gains.sort_values(kind="stable")
    return {
        **_window_stats(gains),
        "drop_best_5": _window_stats(ordered.iloc[:-5].sort_index()),
        "drop_worst_5": _window_stats(ordered.iloc[5:].sort_index()),
        "drop_best_and_worst_5": _window_stats(ordered.iloc[5:-5].sort_index()),
    }


def evaluate(panel: Path, official: Path, feeds: Path, runs: Path, out: Path, *,
             start: str, stop: str, break_at: str | None = None) -> dict:
    first, end = pd.to_datetime([start, stop], utc=True)
    if first >= end or any(stamp != stamp.normalize() for stamp in (first, end)):
        raise ValueError("Use an ordered range of UTC delivery dates with an exclusive stop.")
    windows = {"all": (first, end)}
    if break_at is not None:
        split_day = pd.to_datetime(break_at, utc=True)
        if not first < split_day < end or split_day != split_day.normalize():
            raise ValueError("Choose a UTC split date within the scored window.")
        windows |= {"initial": (first, split_day), "latest": (split_day, end)}

    out.mkdir(parents=True, exist_ok=True)
    columns = [*trading._FEATURES[:-1], "da", "settlement", "team_mwh"]
    frame = pd.read_parquet(panel, columns=columns).sort_index()
    if not isinstance(frame.index, pd.DatetimeIndex) or str(frame.index.tz) != "UTC" or not frame.index.is_unique:
        raise ValueError("The forecast panel requires a unique UTC hourly index.")
    hours = pd.date_range(first, end, inclusive="left", freq="h", unit=frame.index.unit)
    test, replays, receipts = trading._prepare_cached(frame.reindex(hours), official, feeds, out)
    paired, source_books, audit = {}, {}, []
    test[_MIN_ORDER] = 1 / _VOLUME_TICKS
    round_ids = set()
    for (day, rows), receipt in zip(test.groupby(test.index.normalize(), sort=False), receipts, strict=True):
        entry = {"day": str(day.date()), "receipt": receipt, "round_id": None, "reason": None}
        try:
            if day not in replays:
                raise ValueError(receipt["reason"] or "Receipt and auction parity unavailable.")
            if not rows[["buy_cap", "sell_cap"]].eq(_CAP).all().all():
                raise ValueError("Expected 180 MW on both sides for every delivery product.")
            if rows["gate_utc"].isna().any() or rows["gate_utc"].nunique() != 1:
                raise ValueError("Expected one gate timestamp for every opening product.")
            if not np.isfinite(rows[["da_hat", "settlement_hat"]].to_numpy(dtype=float)).all():
                raise ValueError("The clean auction and settlement forecast tape is incomplete.")
            round_id, orders = _actual_orders(rows, replays[day], official)
            if round_id in round_ids:
                raise ValueError(f"Duplicate archived round ID {round_id}.")
            raw = trading._read(official / f"{day.date()}.json.gz")
            limits = raw["brief"]["order_constraints"]
            minimum_mw = float(limits.get("min_order_volume_mw", 1 / _VOLUME_TICKS))
            if not np.isfinite(minimum_mw) or minimum_mw < 0:
                raise ValueError("Invalid brief minimum order volume.")
            entry["round_id"] = round_id
            round_ids.add(round_id)
            test.loc[rows.index, _MIN_ORDER] = minimum_mw
            paired[day] = replays[day]
            source_books[entry["day"]] = orders
        except (KeyError, OSError, TypeError, ValueError) as error:
            entry["reason"] = str(error)
        audit.append(entry)
    _write_json(out / "price_sizing_audit.json", {"days": audit})
    if not paired:
        raise ValueError("No 180 MW dates passed forecast, book and receipt parity.")

    admitted = test.loc[test.index.normalize().isin(paired)]
    actions, fields = _actual_actions(admitted, source_books)
    test = test.join(actions.reindex(test.index, fill_value=0))
    train = frame.loc[frame.index < first].copy()
    train[trading._TIME] = train.index
    periods = [day.strftime("%Y-%m-%d") for day in paired]
    phase = f"price_sizing_as_played_{first:%Y%m%d}_{end:%Y%m%d}"
    options = {"zone": "dev", "runs_dir": runs, "check_causality": True}
    receipt, _ = run_evaluation(
        trading._TradingProblem(train, test, paired, phase, 0., True, {}, True),
        trading._ReceiptReference(), note="grid-price-sizing:actual-receipts", **options,
    )
    _paired(receipt, periods, runs)

    policy, cache, scenarios = _ConditionalSizing(fields), {}, {}
    for impact in trading._SCENARIOS:
        scorer = _SizingReplay(train, test, paired, phase, impact, False, cache, False, fields=fields, windows=windows)
        native, _ = run_evaluation(
            scorer, policy, baseline_run_id=receipt.run_id, note=f"grid-price-sizing:as-played:K={impact:g}", **options,
        )
        _paired(native, periods, runs)
        if (native.period_scores != receipt.period_scores or not native.gate["identical"] or
                native.extra_metrics["changed_book_hours"] != 0):
            raise ValueError("Unchanged order size mode failed exact receipt parity.")

        def compare(flag, baseline, label):
            candidate, _ = run_evaluation(
                scorer, policy, params={flag: True}, baseline_run_id=baseline.run_id,
                note=f"grid-price-sizing:{flag}-vs-{label}:K={impact:g}", **options,
            )
            _paired(candidate, periods, runs)
            evidence = _evidence(candidate, baseline)
            gains = pd.Series(evidence["daily_delta_eur"])
            dates = pd.to_datetime(gains.index, utc=True)
            evidence["by_window"] = {
                name: {**_trimmed_window(gains.loc[(dates >= lo) & (dates < hi)]),
                       "activity": {key.removeprefix(f"{name}_"): value for key, value in candidate.extra_metrics.items()
                                    if key.startswith(f"{name}_")}}
                for name, (lo, hi) in windows.items()
            }
            return candidate, evidence

        probability, probability_evidence = compare("conditional_sizing", native, "as-played")
        payoff, payoff_evidence = compare("payoff_weighted_sizing", native, "as-played")
        paired_payoff, payoff_vs_probability = compare("payoff_weighted_sizing", probability, "conditional-probability")
        if payoff.period_scores != paired_payoff.period_scores:
            raise ValueError("Payoff-weighted sizes changed across paired baselines.")
        scenarios[str(impact)] = {
            "native_vs_receipts": _pnl_evidence(native, receipt), "conditional_sizing": probability_evidence,
            "payoff_weighted_sizing": {"native": payoff_evidence, "conditional_probability": payoff_vs_probability},
        }

    report = {
        "book_source": "as_played",
        "mechanic": "Same-UTC-hour paired DA and RT forecast errors from complete 180 MW days ending by the gate, "
                    "through D−2, simulate current prices around the clean forecasts. For scenarios crossing each "
                    "original limit, volume is scaled by twice the Jeffreys probability of a profitable spread. "
                    "Ties give half a win. No historical fills gives a multiplier of one. The side cap is allocated "
                    "proportionally when binding, with volumes rounded down to 0.001 MW and below-minimum sizes omitted.",
        "payoff_weighted_mechanic": "The same filling scenarios scale volume by one plus the signed sum of profit "
                                    "margins divided by their absolute sum plus their mean absolute margin. Empty "
                                    "or zero-margin scenarios keep the native multiplier of one.",
        "sources": _sources(panel, None, official),
        "windows": {name: {"start_utc": lo.isoformat(), "stop_utc_exclusive": hi.isoformat()}
                    for name, (lo, hi) in windows.items()},
        "coverage": {"requested_days": len(audit), "paired_days": len(paired), "paired_hours": len(admitted),
                     "excluded_days": [day for day in audit if day["reason"] is not None]},
        "actual_receipts": _pnl_evidence(receipt),
        "scenarios": scenarios,
    }
    _write_json(out / "price_sizing.json", report)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("panel", "official", "feeds", "runs", "out"):
        parser.add_argument(f"--{flag}", type=Path, required=True)
    parser.add_argument("--start", required=True)
    parser.add_argument("--stop", required=True, help="Exclusive UTC delivery date.")
    parser.add_argument("--break-at", help="First UTC date of a second diagnostic window.")
    args = parser.parse_args()
    evaluate(args.panel, args.official, args.feeds, args.runs, args.out,
             start=args.start, stop=args.stop, break_at=args.break_at)


if __name__ == "__main__":
    main()
