"""Harness replay of frozen price forecasts on receipt-verified auction curves."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from hashlib import file_digest, sha256
from pathlib import Path
import json
import re

import numpy as np
import pandas as pd

from research.grid_model.execution import Curve, reclear_hour, validate_hour
from research.grid_model.panel import GAME, _read, curves_for_day
from sf_harness.core import DatasetSplit, EvaluationOutput, RunSummary, compute_data_fingerprint
from sf_harness.evaluator import run_evaluation
from sf_harness.stats import verdict_tag
from sf_harness.store import load_summary
from sf_harness.strategies.grid_market import book


_HOURS = 24
_DAY = pd.Timedelta(days=1)
_TIME = "__delivery_utc__"
_COUNT = "max_orders_per_side_per_product"
_FEATURES = ("gate_utc", "da_hat", "settlement_hat", "buy_cap", "sell_cap", "price_floor", "price_cap", _COUNT)
_SCENARIOS = (0.0, 0.0087, 0.02, 0.028)
_RECEIPT_EUR_TOLERANCE = 0.005


@dataclass(frozen=True)
class _DayReplay:
    curves: tuple[Curve, ...]
    old_orders: tuple[list[dict], ...]
    da: np.ndarray
    settlement: np.ndarray
    actual_mwh: np.ndarray
    actual_pnl: np.ndarray
    replay_pnl: np.ndarray
    fingerprint: str


def _final_book(raw: dict, feeds: Path, day: pd.Timestamp) -> tuple[list[dict], float, str]:
    """Choose authoritative order-level evidence, including genuinely empty books."""
    original = raw.get("book")
    if raw.get("unsubmitted"):
        if not isinstance(original, dict) or original.get("orders") != [] or original.get("revision") != 0:
            raise ValueError("unsubmitted round without an empty zero-revision opening book")
        return [], 0.0, "unsubmitted"

    if isinstance(original, dict) and isinstance(original.get("orders"), list):
        final, source = original, "original_book"
    else:
        payload = _read(feeds / f"{day.date()}-book.json.gz")
        final, source = payload.get("book", payload), "supplemental_book"

    if final.get("round_id") != raw["release"]["source_round_id"]:
        raise ValueError("final book and official release have different round IDs")
    if final.get("game_id", raw["game"]) != raw["game"] or final.get("history_revision", raw["revision"]) != raw["revision"]:
        raise ValueError("final book and official release have different games or revisions")
    pinned_team = raw["team"]
    if isinstance(pinned_team, dict):
        pinned_team = pinned_team.get("team_id", pinned_team.get("id"))
    if pinned_team and final.get("team_id", pinned_team) != pinned_team:
        raise ValueError("final book and official release have different teams")
    if final.get("voided_by"):
        raise ValueError("final book is voided")
    orders = final["orders"]
    if not isinstance(orders, list):
        raise ValueError("final submitted orders are missing")
    score = final["score"]
    if not orders and score is None:
        return orders, 0.0, source
    return orders, float(score["pnl_eur"]), source


def _hourly_receipts(orders: list[dict], products: pd.DatetimeIndex) -> tuple[tuple[list[dict], ...], np.ndarray, np.ndarray]:
    hourly = tuple([] for _ in products)
    energy, pnl = np.zeros(len(products)), np.zeros(len(products))
    index = {when: i for i, when in enumerate(products)}
    for order in orders:
        hour = index.get(pd.to_datetime(order["delivery_utc"], utc=True))
        if hour is None:
            raise ValueError("final book contains an order outside its official delivery grid")
        side = order["side"]
        if side not in ("buy", "sell") or order.get("pnl_available") is False or order.get("pnl_eur") is None:
            raise ValueError("final book contains an order without a settled receipt")
        signed_fill = (1 if side == "buy" else -1) * abs(float(order["energy_mwh"]))
        order_pnl = float(order["pnl_eur"])
        if not np.isfinite([signed_fill, order_pnl]).all():
            raise ValueError("final book contains nonfinite settled energy or PnL")
        hourly[hour].append(order)
        energy[hour] += signed_fill
        pnl[hour] += order_pnl
    return hourly, energy, pnl


def _audit_day(day: pd.Timestamp, frame: pd.DataFrame, raw: dict, feeds: Path,
               cached: dict) -> tuple[dict, _DayReplay | None]:
    report = {"day": day.strftime("%Y-%m-%d"), "status": "excluded", "source": None, "reason": None}
    invalid = []
    orders, round_pnl, report["source"] = _final_book(raw, feeds, day)
    hourly, actual_mwh, actual_pnl = _hourly_receipts(orders, frame.index)
    da = frame["da"].to_numpy(float)
    settlement = frame["settlement"].to_numpy(float)
    if not np.isfinite([da, settlement]).all() or not np.isfinite(round_pnl):
        raise ValueError("official market prices or round score are incomplete")
    if not np.allclose(actual_pnl, actual_mwh * (settlement - da), atol=_RECEIPT_EUR_TOLERANCE, rtol=0):
        invalid.append("hourly receipt PnL")
    if not np.isclose(actual_pnl.sum(), round_pnl, rtol=0, atol=_RECEIPT_EUR_TOLERANCE):
        invalid.append("round receipt PnL")
    if not np.allclose(actual_mwh, frame["team_mwh"], rtol=0, atol=1e-6):
        invalid.append("official team positions")

    curves = tuple(curves_for_day(feeds, day))
    digest = sha256()
    for hour in curves:
        for values in hour:
            digest.update(np.asarray(values, dtype="<f8").tobytes())
    digest.update(json.dumps(orders, sort_keys=True).encode())
    digest.update(np.asarray([da, settlement, actual_mwh, actual_pnl, frame["team_mwh"]], dtype="<f8").tobytes())
    fingerprint = digest.hexdigest()
    if not invalid and cached.get("fingerprint") == fingerprint:
        replay_pnl = np.asarray(cached["replay_pnl"], dtype=float)
        if replay_pnl.shape == (_HOURS,) and np.isfinite(replay_pnl).all():
            report = dict(cached["report"], source=report["source"])
            return report, _DayReplay(curves, hourly, da, settlement, actual_mwh, actual_pnl, replay_pnl, fingerprint)

    replay_pnl = np.full(_HOURS, np.nan)
    failures = []
    max_price_error, max_fill_error = 0.0, 0.0
    removal_shortfall = 0.0
    for i, (curve, old_orders, price, realized) in enumerate(zip(curves, hourly, da, settlement, strict=True)):
        try:
            parity = validate_hour(curve, old_orders, price)
        except (ValueError, KeyError, TypeError) as exc:
            failures.append(f"{i:02d}h removal: {exc}")
            continue
        if not parity["price_ok"]:
            failures.append(f"{i:02d}h DA {parity['computed_da']:.8g} vs {price:.8g}")
        if not parity["fills_ok"]:
            fills = parity["computed_fills_mw"].tolist()
            expected = parity["receipt_fills_mw"].tolist()
            failures.append(f"{i:02d}h fills {fills} vs {expected}")
        if np.isfinite(parity["computed_da"]):
            max_price_error = max(max_price_error, abs(parity["computed_da"] - price))
            replay_pnl[i] = parity["computed_net_mw"] * (realized - parity["computed_da"])
        max_fill_error = max(max_fill_error, float(np.max(
            np.abs(parity["computed_fills_mw"] - parity["receipt_fills_mw"]), initial=0.0,
        )))
        removal_shortfall += parity["removal_shortfall_mw"]

    report.update(
        order_count=len(orders),
        max_da_error_eur_mwh=max_price_error,
        max_order_fill_error_mw=max_fill_error,
        removal_rounding_mw=removal_shortfall,
        receipt_pnl_eur=round_pnl,
        replay_pnl_eur=float(replay_pnl.sum()) if np.isfinite(replay_pnl).all() else None,
    )
    if invalid or failures:
        report["reason"] = " | ".join(invalid + failures)
        return report, None

    report["status"] = "paired"
    return report, _DayReplay(curves, hourly, da, settlement, actual_mwh, actual_pnl, replay_pnl, fingerprint)


def _prepare(x: pd.DataFrame, official: Path, feeds: Path,
             cached: dict) -> tuple[pd.DataFrame, dict[pd.Timestamp, _DayReplay], list[dict]]:
    if x.empty or not isinstance(x.index, pd.DatetimeIndex) or str(x.index.tz) != "UTC" or len(x) % _HOURS:
        raise ValueError("Trading requires a complete UTC hourly panel")
    expected = pd.date_range(x.index[0].normalize(), periods=len(x), freq="h")
    if not x.index.equals(expected):
        raise ValueError("Trading requires ordered, contiguous UTC days")
    predictors = x.loc[:, [*_FEATURES[:-1], "da", "settlement"]].copy()
    predictors[_TIME] = x.index
    predictors[_COUNT] = 0.0
    days, report = {}, []
    for day, daily in x.groupby(x.index.normalize(), sort=False):
        try:
            raw = _read(official / f"{day.date()}.json.gz")
            if raw["game"] != GAME or raw["revision"] != 0 or raw["brief"]["delivery_day"] != day.strftime("%Y-%m-%d"):
                raise ValueError("official brief does not match the pinned game, revision and delivery day")
            limits = raw["brief"]["order_constraints"]
            order_limit = limits.get(_COUNT)
            predictors.loc[daily.index, _COUNT] = 1 if order_limit is None else order_limit
            outcome, replay = _audit_day(day, daily, raw, feeds, cached.get(day.strftime("%Y-%m-%d"), {}))
        except (OSError, KeyError, ValueError, TypeError) as exc:
            outcome = {"day": day.strftime("%Y-%m-%d"), "status": "excluded", "reason": f"{type(exc).__name__}: {exc}"}
            replay = None
        report.append(outcome)
        if replay is not None:
            days[day] = replay
    return predictors, days, report


def _gate_brief(rows: pd.DataFrame) -> dict:
    row = rows.iloc[0]
    return {
        "products": rows.index.tolist(),
        "order_constraints": {
            "price_floor_eur_mwh": row["price_floor"],
            "price_cap_eur_mwh": row["price_cap"],
            "max_buy_mw_per_product": row["buy_cap"],
            "max_sell_mw_per_product": row["sell_cap"],
            _COUNT: row[_COUNT],
        },
    }


class FrozenTradingPolicy:
    """Produce two [limit price, volume] pairs per hour using only gate information."""

    DEFAULTS = {"paired_error_book": False}

    def __init__(self, name: str) -> None:
        self.name = name

    def fit_predict(self, split: DatasetSplit, params: dict) -> np.ndarray:
        frame = pd.concat([split.train_df, split.test_df])
        actions = np.zeros((len(split.test_df), 2, 2), dtype=float)
        da_hat = frame["da_hat"].to_numpy(float)
        settlement_hat = frame["settlement_hat"].to_numpy(float)
        if not params["paired_error_book"]:
            rows = split.test_df
            basis = settlement_hat[len(split.train_df):] - da_hat[len(split.train_df):]
            valid = np.isfinite(basis) & (rows[_COUNT].to_numpy(float) > 0)
            valid &= rows["price_floor"].to_numpy(float) <= rows["price_cap"].to_numpy(float)
            for column, sign, price, volume in ((0, 1, "price_cap", "buy_cap"), (1, -1, "price_floor", "sell_cap")):
                eligible = valid & (sign * basis > 0) & (rows[volume].to_numpy(float) >= 5)
                actions[eligible, column, 0] = rows.loc[eligible, price]
                actions[eligible, column, 1] = rows.loc[eligible, volume]
            return actions

        da_errors = (frame["da"].to_numpy(float) - da_hat).reshape(-1, _HOURS)
        rt_errors = (frame["settlement"].to_numpy(float) - settlement_hat).reshape(-1, _HOURS)
        days = frame.index[::_HOURS]
        warmup_days = len(split.train_df) // _HOURS
        for i, day in enumerate(days[warmup_days:], start=warmup_days):
            start, stop = i * _HOURS, (i + 1) * _HOURS
            rows = frame.iloc[start:stop]
            gate = pd.to_datetime(rows["gate_utc"].iat[0], utc=True)
            mature = (days <= day - 2 * _DAY) & (days + _DAY <= gate)
            orders = book(_gate_brief(rows), da_hat[start:stop], settlement_hat[start:stop],
                          da_errors[mature], rt_errors[mature])
            offset = (i - warmup_days) * _HOURS
            for order in orders:
                side = 0 if order["side"] == "buy" else 1
                row = offset + order["delivery_utc"].hour
                actions[row, side] = order["price_eur_mwh"], order["volume_mw"]
        return actions


class _ReceiptReference:
    """The scorer supplies the recorded incumbent outcome; the policy sees no receipt data."""

    name = "grid_trading_incumbent_receipts"
    DEFAULTS = {}

    def fit_predict(self, split: DatasetSplit, params: dict) -> np.ndarray:
        return np.zeros((len(split.test_df), 2, 2), dtype=float)


class _TradingProblem:
    metric_name = "daily_pnl_eur"
    higher_is_better = True

    def __init__(self, train: pd.DataFrame, test: pd.DataFrame, replays: dict, phase: str,
                 settlement_impact: float, reference: bool, cache: dict, receipt_diagnostics: bool) -> None:
        self.name = f"grid_trading_{phase}"
        self._train, self._test = train, test
        self._replays = replays
        self._settlement_impact = settlement_impact
        self._reference = reference
        self._cache = cache
        self._receipt_diagnostics = receipt_diagnostics

    def load_full_data(self, allow_holdout: bool = False) -> pd.DataFrame:
        return pd.concat([self._train, self._test])

    def load_split(self, zone: str) -> DatasetSplit:
        if zone != "dev":
            raise ValueError("Frozen model replay is limited to the harness dev zone")
        return DatasetSplit(zone, self._train, self._test, "settlement", _TIME, list(_FEATURES), _HOURS)

    def _clear(self, day: pd.Timestamp, replay: _DayReplay, actions: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        key = (day, actions.tobytes())
        if key not in self._cache:
            prices, filled = np.full(_HOURS, np.nan), np.zeros(_HOURS)
            for i, (curve, old) in enumerate(zip(replay.curves, replay.old_orders, strict=True)):
                desired = [
                    {"side": side, "price_eur_mwh": float(price), "volume_mw": float(volume)}
                    for side, (price, volume) in zip(("buy", "sell"), actions[i], strict=True) if volume > 0
                ]
                prices[i], filled[i] = reclear_hour(curve, old, desired)
            # An unchanged tick can use the original unrounded DA from the
            # official release. New clearing levels have only curve precision.
            same_level = np.isclose(prices, replay.da, atol=0.00005 + 1e-9, rtol=0)
            prices[same_level] = replay.da[same_level]
            self._cache[key] = (prices, filled)
        return self._cache[key]

    def score(self, split: DatasetSplit, y_pred: np.ndarray) -> EvaluationOutput:
        if y_pred.shape != (len(split.test_df), 2, 2) or not np.isfinite(y_pred).all():
            raise ValueError("Expected finite (hours, sides, limit/volume) order actions")
        if (y_pred[:, :, 1] < 0).any():
            raise ValueError("Order quantities cannot be negative")
        period_ids, market_truth, hashes, daily, hourly = [], [], [], [], []
        for i, day in enumerate(split.test_df.index[::_HOURS]):
            replay = self._replays.get(day)
            if replay is None:
                continue
            period_ids.append(day.strftime("%Y-%m-%d"))
            hashes.append(replay.fingerprint)
            market_truth.append(np.stack([replay.da, replay.settlement, replay.actual_mwh, replay.actual_pnl]))
            if self._reference:
                pnl = replay.actual_pnl
                da, filled, rt = replay.da, replay.actual_mwh, replay.settlement
            else:
                da, filled = self._clear(day, replay, y_pred[i * _HOURS:(i + 1) * _HOURS])
                rt = replay.settlement - self._settlement_impact * (filled - replay.actual_mwh)
                pnl = np.where(filled == 0, 0, filled * (rt - da))
            if not np.isfinite(pnl).all():
                raise ValueError(f"Counterfactual PnL is nonfinite on {day.date()}")
            daily.append(float(pnl.sum()))
            traces = [pnl, da, rt, filled]
            if self._receipt_diagnostics:
                traces.extend([replay.actual_pnl, replay.replay_pnl])
            hourly.append(np.stack(traces))
        if not daily:
            raise ValueError("No whole-day receipt and auction parity in the requested replay window")
        fingerprint = compute_data_fingerprint(
            self.name, split.zone, period_ids, np.asarray(market_truth), {"curves_and_books": hashes},
        )
        traces = np.concatenate(hourly, axis=1)
        metrics = {
            "incremental_rt_impact_eur_mwh_per_mw": self._settlement_impact,
            "paired_hours": len(period_ids) * _HOURS,
        }
        columns = ["pnl_eur", "da", "settlement", "filled_mwh"]
        if self._receipt_diagnostics:
            parity_delta = traces[5] - traces[4]
            metrics["simulated_minus_incumbent_receipts_eur"] = float(parity_delta.sum())
            metrics["max_hourly_incumbent_replay_error_eur"] = float(np.max(np.abs(parity_delta)))
            columns.extend(["incumbent_receipt_eur", "incumbent_replayed_eur"])
        return EvaluationOutput(
            self.metric_name, self.higher_is_better, period_ids, np.asarray(daily), fingerprint,
            extra_metrics=metrics, timestamps=[
                f"{day}T{hour:02d}:00:00Z" for day in period_ids for hour in range(_HOURS)
            ],
            hourly_results=dict(zip(columns, traces.tolist(), strict=True)),
        )


def _summary(summary: RunSummary, baseline: RunSummary | dict | None = None) -> dict:
    result = {
        "run_id": summary.run_id,
        "n_days": summary.n_periods,
        "period_ids": summary.period_ids,
        "total_pnl_eur": float(np.sum(summary.period_scores)),
        "mean_pnl_eur_day": summary.mean_score,
        **summary.extra_metrics,
    }
    if baseline is None:
        return result
    baseline_id = baseline["run_id"] if isinstance(baseline, dict) else baseline.run_id
    baseline_scores = baseline["period_scores"] if isinstance(baseline, dict) else baseline.period_scores
    delta = pd.Series(np.asarray(summary.period_scores) - baseline_scores, index=summary.period_ids)
    monthly = delta.groupby(delta.index.str[:7]).sum()
    ex_top5 = delta.drop(delta.nlargest(5).index)
    result.update(
        baseline_run_id=baseline_id,
        gate=summary.gate,
        verdict=verdict_tag(summary.gate),
        daily_delta_eur=delta.to_dict(),
        total_delta_eur=float(delta.sum()),
        delta_eur_day=summary.gate["raw_delta"],
        t=summary.gate["t_stat"],
        delta_ex_top5_eur_day=float(ex_top5.mean()) if len(ex_top5) else None,
        monthly_delta_eur=monthly.to_dict(),
        positive_months=int((monthly > 0).sum()),
        negative_months=int((monthly < 0).sum()),
        flat_months=int((monthly == 0).sum()),
    )
    return result


def _evaluate_window(train: pd.DataFrame, test: pd.DataFrame, replays: dict, phase: str, runs_dir: Path | None,
                     cache: dict, *, compare_receipts: bool) -> dict:
    reference = None
    if compare_receipts:
        reference, _ = run_evaluation(
            _TradingProblem(train, test, replays, phase, 0.0, True, cache, True),
            _ReceiptReference(), zone="dev", runs_dir=runs_dir, note="grid-trading:incumbent-receipts",
        )
    policies = {}
    raw_baselines = {}
    for name, paired in (("unconditional", False), ("paired_error", True)):
        scenarios = {}
        for impact in _SCENARIOS:
            baseline = reference if compare_receipts else raw_baselines.get(impact)
            result, _ = run_evaluation(
                _TradingProblem(train, test, replays, phase, impact, False, cache, compare_receipts),
                FrozenTradingPolicy(f"grid_trading_{name}_{impact:g}"),
                params={"paired_error_book": paired}, baseline_run_id=None if baseline is None else baseline.run_id,
                zone="dev", runs_dir=runs_dir, note=f"grid-trading:{name}:incremental-rt-K={impact:g}",
            )
            if not paired:
                raw_baselines[impact] = result
            scenarios[str(impact)] = _summary(result, baseline)
        policies[name] = scenarios
    return {"incumbent": _summary(reference), **policies} if reference is not None else policies


def _read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, value: dict) -> None:
    pending = path.with_suffix(".part")
    pending.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    pending.replace(path)


def _prepare_cached(x: pd.DataFrame, official: Path, feeds: Path, outdir: Path) -> tuple[pd.DataFrame, dict, list[dict]]:
    path = outdir / "trading_parity_cache.json"
    digest = sha256()
    for filename in ("trading.py", "execution.py", "panel.py"):
        digest.update(Path(__file__).with_name(filename).read_bytes())
    source = digest.hexdigest()
    cache = _read_json(path) if path.is_file() else {}
    previous = cache.get("days", {}) if cache.get("source_sha256") == source else {}
    predictors, replays, audit = _prepare(x, official, feeds, previous)
    report = {day["day"]: day for day in audit}
    payload = {}
    for day, replay in replays.items():
        key = day.strftime("%Y-%m-%d")
        payload[key] = {"fingerprint": replay.fingerprint, "replay_pnl": replay.replay_pnl.tolist(), "report": report[key]}
    _write_json(path, {"source_sha256": source, "days": payload})
    return predictors, replays, audit


def evaluate_trade(x: pd.DataFrame, official: Path, feeds: Path, split_days: int,
                   outdir: Path, runs_dir: Path | None) -> dict:
    """Run the frozen price forecasts against incumbent receipts on two fixed dev windows."""
    official, feeds, outdir = Path(official), Path(feeds), Path(outdir)
    if not 0 < split_days * _HOURS < len(x):
        raise ValueError("Expected nonempty selection and confirmation trading windows")
    outdir.mkdir(parents=True, exist_ok=True)
    predictors, replays, audit = _prepare_cached(x, official, feeds, outdir)
    cutoff = predictors.index[0] + split_days * _DAY
    before = predictors.index < cutoff
    prior, later = predictors.loc[before], predictors.loc[~before]
    audit_frame = pd.DataFrame(audit)
    audit_frame["window"] = np.where(pd.to_datetime(audit_frame["day"], utc=True) < cutoff, "selection", "confirmation")
    audit_frame.to_csv(outdir / "trading_audit.csv", index=False)
    coverage = audit_frame.groupby(["window", "status"]).size().unstack(fill_value=0).to_dict("index")
    windows = {"selection": (prior.iloc[:0], prior), "confirmation": (prior, later)}
    caches = {phase: {} for phase in windows}
    criteria = {
        "confirmation_start_utc": cutoff.isoformat(),
        "coverage": coverage,
        "score": "daily EUR PnL, exact published-curve DA replay",
        "rt_sensitivity": "RT alternative = RT observed - K * (candidate MWh - incumbent MWh)",
    }
    isolated = {
        phase: _evaluate_window(train, test, replays, phase, runs_dir, caches[phase], compare_receipts=False)
        for phase, (train, test) in windows.items()
    }
    _write_json(outdir / "trading_execution_isolation.json", {**criteria, **isolated})
    report = {**criteria, "execution_isolation": isolated}
    for phase, (train, test) in windows.items():
        report[phase] = _evaluate_window(train, test, replays, phase, runs_dir, caches[phase], compare_receipts=True)
    _write_json(outdir / "trading.json", report)
    return report


def evaluate_trade_variant(x: pd.DataFrame, official: Path, feeds: Path, split_days: int,
                           outdir: Path, runs_dir: Path | None, *, variant: str,
                           paired_error_book: bool = True, phases: tuple[str, ...] = ("confirmation",)) -> dict:
    """Gate one frozen upstream forecast replacement against the unchanged trading policy."""
    if re.fullmatch(r"[a-z0-9][a-z0-9_-]*", variant) is None:
        raise ValueError("Trading variant names must use lowercase letters, digits, underscores or hyphens")
    official, feeds, outdir = Path(official), Path(feeds), Path(outdir)
    frozen = _read_json(outdir / "trading.json")
    predictors, replays, _ = _prepare_cached(x, official, feeds, outdir)
    cutoff = predictors.index[0] + split_days * _DAY
    if frozen["confirmation_start_utc"] != cutoff.isoformat():
        raise ValueError("Variant delivery windows differ from the frozen replay")
    before = predictors.index < cutoff
    prior, later = predictors.loc[before], predictors.loc[~before]
    policy_name = "paired_error" if paired_error_book else "unconditional"
    windows = {"selection": (prior.iloc[:0], prior), "confirmation": (prior, later)}
    if not phases or set(phases) - set(windows):
        raise ValueError("Trading variants need a selection or confirmation window")
    report = {}
    for phase in dict.fromkeys(phases):
        train, test = windows[phase]
        cache = {}
        results = {}
        for impact in _SCENARIOS:
            key = str(impact)
            baseline_id = frozen[phase][policy_name][key]["run_id"]
            baseline = load_summary(baseline_id, runs_dir=runs_dir)
            summary, _ = run_evaluation(
                _TradingProblem(train, test, replays, phase, impact, False, cache, True),
                FrozenTradingPolicy(f"grid_trading_{policy_name}_{variant}_{impact:g}"),
                params={"paired_error_book": paired_error_book}, baseline_run_id=baseline_id,
                zone="dev", runs_dir=runs_dir, note=f"grid-trading:{variant}:incremental-rt-K={impact:g}",
            )
            results[key] = _summary(summary, baseline)
        report[phase] = results
    _write_json(outdir / f"trading_{variant}.json", report)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--study-dir", type=Path, required=True)
    parser.add_argument("--official", type=Path, required=True)
    parser.add_argument("--feeds", type=Path, required=True)
    parser.add_argument("--runs-dir", type=Path, required=True)
    args = parser.parse_args()
    frozen = _read_json(args.study_dir / "frozen.json")
    metadata = _read_json(args.study_dir / "panel_predictions.json")
    source = args.study_dir / "panel_predictions.parquet"
    with source.open("rb") as data:
        prediction_hash = file_digest(data, "sha256").hexdigest()
    if metadata["key"] != frozen or metadata["sha256"] != prediction_hash:
        raise ValueError("Prediction panel does not match the frozen study and its recorded hash")
    frame = pd.read_parquet(source)
    evaluate_trade(frame, args.official, args.feeds, frozen["selection_days"], args.study_dir, args.runs_dir)


if __name__ == "__main__":
    main()
