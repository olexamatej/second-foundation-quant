"""Learn one-tranche size changes from mature, receipt-anchored auction replays."""

from __future__ import annotations

import argparse
from collections.abc import Callable
from dataclasses import dataclass, replace
from hashlib import sha256
from inspect import getsourcefile
from pathlib import Path

import numpy as np
import pandas as pd

from research.grid_model import execution, trading
from research.grid_model.extension_eval import _pnl_evidence
from research.grid_model.price_sizing import _CAP, _HOURS, _MIN_ORDER, _SizingReplay, _trimmed_window
from research.grid_model.spread_veto import _actual_actions, _actual_orders, _evidence, _sources
from research.grid_model.study import _digest, _read_json, _write_json
from research.grid_model.upgrade_execution import _paired
from sf_harness.evaluator import run_evaluation


_R3 = pd.Timestamp("2026-11-23", tz="UTC")
_LABEL_K = 0.02
_ACTIONS = ("increase_buy", "decrease_buy", "increase_sell", "decrease_sell")
_CHANGES = ((1, 1), (1, -1), (-1, 1), (-1, -1))
_LABELS = [f"pnl_uplift_{action}" for action in _ACTIONS]
_BOOK_FEATURES = [f"native_{side}_{field}" for side in ("buy", "sell") for field in ("mw", "orders", "limit", "width")]
_ACTION_FEATURES = [f"{field}_{action}" for field in ("available", "changed_mw") for action in _ACTIONS]
_LEARNER_COLUMNS = ["gate_utc", "buy_cap", "sell_cap", "da_hat", "settlement_hat", *_BOOK_FEATURES, *_ACTION_FEATURES, *_LABELS]


def marginal_books(orders: np.ndarray, *, buy_cap: float, sell_cap: float, minimum_mw: float = 0.001) -> np.ndarray:
    """Build hold and four one-tranche alternatives from [side ±1, limit, MW] rows."""
    native = np.asarray(orders, dtype=float)
    if native.ndim != 2 or native.shape[1] != 3:
        raise ValueError("Expected order rows with side, price and MW.")
    books = np.repeat(native[None, :, :], len(_ACTIONS) + 1, axis=0)
    for action, (side, direction) in enumerate(_CHANGES, start=1):
        selected = (native[:, 0] == side) & (native[:, 2] > 0)
        count = int(selected.sum())
        if count == 0:
            continue
        sizes = native[selected, 2]
        total = float(sizes.sum())
        tranche = total / count
        cap = buy_cap if side == 1 else sell_cap
        target = min(total + tranche, cap) if direction == 1 else max(0.0, total - tranche)
        if (direction == 1 and target - total < 1 / execution._VOLUME_TICKS - 1e-12) or target == total:
            continue
        scaled = sizes * (target / total)
        floored = np.floor(scaled * execution._VOLUME_TICKS + 1e-9) / execution._VOLUME_TICKS
        proposed = np.where(floored >= minimum_mw, floored, 0.0)
        # Omitting subminimum orders must never turn an expansion into a reduction.
        if direction * (float(proposed.sum()) - total) >= 1 / execution._VOLUME_TICKS - 1e-12:
            books[action, selected, 2] = proposed
    return books


@dataclass(frozen=True)
class MarginalExperiment:
    name: str
    builder: Callable[..., np.ndarray]
    mechanic: str
    action_descriptions: dict[str, str] | None = None
    volume_divisor: float = 1.0
    hindsight_ceiling: bool = False


_DEFAULT_EXPERIMENT = MarginalExperiment(
    "marginal_execution", marginal_books,
    "At most one side changes per UTC product. An action adds or removes one native average tranche, "
    "scaling that side's existing orders proportionally and leaving other prices and sides unchanged.",
)


def _gate_features(native: np.ndarray, books: np.ndarray, volume_divisor: float = 1.0) -> dict:
    features = {}
    for side, name in ((1, "buy"), (-1, "sell")):
        active = (native[:, 0] == side) & (native[:, 2] > 0)
        quotes = native[active]
        features[f"native_{name}_mw"] = quotes[:, 2].sum()
        features[f"native_{name}_orders"] = len(quotes)
        features[f"native_{name}_limit"] = np.average(quotes[:, 1], weights=quotes[:, 2]) if len(quotes) else np.nan
        features[f"native_{name}_width"] = np.ptp(quotes[:, 1]) if len(quotes) else np.nan
    for action, book in zip(_ACTIONS, books[1:], strict=True):
        ticks = np.rint((book[:, 2] - native[:, 2]) * execution._VOLUME_TICKS).astype(np.int64)
        difference = float(np.abs(ticks).sum()) / (volume_divisor * execution._VOLUME_TICKS)
        features[f"available_{action}"] = int(difference > 0)
        features[f"changed_mw_{action}"] = difference
    return features


def _label_row(replay, hour: int, alternatives: np.ndarray) -> list[float]:
    labels = [0.0] * len(_ACTIONS)
    native = alternatives[0]
    for i, orders in enumerate(alternatives[1:]):
        if np.array_equal(orders, native):
            continue
        proposed = [{"side": "buy" if side == 1 else "sell", "price_eur_mwh": price, "volume_mw": volume}
                    for side, price, volume in orders if volume > 0]
        da, fill = execution.reclear_hour(replay.curves[hour], replay.old_orders[hour], proposed)
        if np.isclose(da, replay.da[hour], atol=0.00005 + 1e-9, rtol=0):
            da = replay.da[hour]
        settlement = replay.settlement[hour] - _LABEL_K * (fill - replay.actual_mwh[hour])
        pnl = 0.0 if fill == 0 else fill * (settlement - da)
        labels[i] = float(pnl - replay.actual_pnl[hour])
    if not np.isfinite(labels).all():
        raise ValueError(f"Historical action labels were nonfinite at UTC hour {hour}.")
    return labels


def _make_labels(frame: pd.DataFrame, paired: dict, fields: list[str], cache_path: Path,
                 experiment: MarginalExperiment) -> pd.DataFrame:
    sources = (__file__, execution.__file__, trading.__file__, getsourcefile(experiment.builder))
    files_digest = "".join(_digest(Path(name)) for name in sources)
    source = sha256(f"{experiment.name}:{experiment.builder.__name__}:{experiment.volume_divisor}:{files_digest}".encode()).hexdigest()
    saved = _read_json(cache_path) if cache_path.is_file() else {}
    if saved and saved.get("experiment", _DEFAULT_EXPERIMENT.name) != experiment.name:
        raise ValueError("Choose a distinct label cache for this set of actions.")
    cache = saved.get("days", {}) if saved.get("source_sha256") == source else {}
    cache_payload = {"experiment": experiment.name, "source_sha256": source, "days": cache}
    results = []
    for count, (day, rows) in enumerate(frame.groupby(frame.index.normalize(), sort=False), start=1):
        native = rows[fields].to_numpy(dtype=float).reshape(len(rows), -1, 3)
        caps = rows[["buy_cap", "sell_cap", _MIN_ORDER]].to_numpy(dtype=float)
        replay = paired.get(day)
        day_id = day.strftime("%Y-%m-%d")
        fingerprint = None if replay is None else sha256(replay.fingerprint.encode() + caps.tobytes()).hexdigest()
        cached = cache.get(day_id, {})
        prior = cached["labels"] if fingerprint is not None and cached.get("fingerprint") == fingerprint else None
        gate, labels = [], []
        for hour, (book, (buy, sell, minimum)) in enumerate(zip(native, caps, strict=True)):
            alternatives = experiment.builder(book, buy_cap=buy, sell_cap=sell, minimum_mw=minimum)
            gate.append(_gate_features(book, alternatives, experiment.volume_divisor))
            if replay is None:
                labels.append([np.nan] * len(_ACTIONS))
            elif prior is not None:
                labels.append(prior[hour])
            else:
                labels.append(_label_row(replay, hour, alternatives))
        if fingerprint is not None and prior is None:
            cache[day_id] = {"fingerprint": fingerprint, "labels": labels}
        results.append(pd.DataFrame(gate, index=rows.index).join(pd.DataFrame(labels, index=rows.index, columns=_LABELS)))
        if count % 40 == 0:
            print(f"Marginal labels through {day_id}", flush=True)
            _write_json(cache_path, cache_payload)
    _write_json(cache_path, cache_payload)
    return pd.concat(results)


class _MarginalPolicy:
    DEFAULTS = {"marginal_book": False, "clean_auction": False, "clean_settlement": False}

    def __init__(self, fields: list[str], experiment: MarginalExperiment) -> None:
        self.name = f"grid_actual_books_{experiment.name}"
        self.fields = fields
        self.builder = experiment.builder
        self.cache = {}

    def fit_predict(self, split, params) -> np.ndarray:
        gate = split.test_df
        orders = gate[self.fields].to_numpy(dtype=float, copy=True).reshape(len(gate), -1, 3)
        if not params["marginal_book"]:
            return orders

        from research.grid_model.marginal_value import predict_actions

        features = "edge" if params["clean_settlement"] else ("auction" if params["clean_auction"] else "book")
        frame = pd.concat([split.train_df[_LEARNER_COLUMNS], gate[_LEARNER_COLUMNS]])
        frame = frame.loc[frame["gate_utc"].notna()]
        key = features, pd.util.hash_pandas_object(frame).to_numpy().tobytes()
        if key not in self.cache:
            selected = pd.Series(predict_actions(frame, feature_set=features), index=frame.index)
            self.cache[key] = selected.reindex(gate.index, fill_value=0).to_numpy(dtype=int)
        choices = self.cache[key]
        if (choices < 0).any() or (choices > len(_ACTIONS)).any():
            raise ValueError("Marginal learner returned an invalid action ID.")
        caps = gate[["buy_cap", "sell_cap", _MIN_ORDER]].to_numpy(dtype=float)
        for index in np.flatnonzero(choices):
            buy, sell, minimum = caps[index]
            orders[index] = self.builder(orders[index], buy_cap=buy, sell_cap=sell, minimum_mw=minimum)[choices[index]]
        return orders


class _MarginalReplay(_SizingReplay):
    def __init__(self, *args, experiment: MarginalExperiment, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.builder = experiment.builder
        self.volume_divisor = experiment.volume_divisor
        self.include_hindsight_ceiling = experiment.hindsight_ceiling and self._settlement_impact == _LABEL_K

    def load_split(self, zone):
        split = super().load_split(zone)
        return replace(split, feature_cols=[*split.feature_cols, *_BOOK_FEATURES, *_ACTION_FEATURES])

    def score(self, split, predictions):
        result = super().score(split, predictions)
        paired = split.test_df.index.normalize().isin(self._replays)
        rows = split.test_df.loc[paired]
        native = rows[self.fields].to_numpy(dtype=float).reshape(len(rows), -1, 3)
        chosen_books = predictions[paired]
        volume_delta = np.rint((chosen_books[:, :, 2] - native[:, :, 2]) * execution._VOLUME_TICKS).astype(np.int64)
        caps = rows[["buy_cap", "sell_cap", _MIN_ORDER]].to_numpy(dtype=float)
        choices = np.zeros(len(rows), dtype=int)
        for i in np.flatnonzero((chosen_books != native).any(axis=(1, 2))):
            buy, sell, minimum = caps[i]
            alternatives = self.builder(native[i], buy_cap=buy, sell_cap=sell, minimum_mw=minimum)
            matching = np.flatnonzero((alternatives == chosen_books[i]).all(axis=(1, 2)))
            if len(matching) != 1:
                raise ValueError("An emitted book does not identify one unique marginal action.")
            choices[i] = matching[0]
        action_masks = []
        for i, action in enumerate(_ACTIONS, start=1):
            mask = choices == i
            action_masks.append(mask)
            for name, (start, stop) in self.windows.items():
                result.extra_metrics[f"{name}_{action}_hours"] = int((mask & (rows.index >= start) & (rows.index < stop)).sum())
        for name, (start, stop) in self.windows.items():
            within = (rows.index >= start) & (rows.index < stop)
            result.extra_metrics[f"{name}_mw_moved"] = float(
                np.abs(volume_delta[within]).sum() / (self.volume_divisor * execution._VOLUME_TICKS)
            )
            if self.include_hindsight_ceiling and within.any():
                best = np.maximum(rows.loc[within, _LABELS].to_numpy(dtype=float).max(axis=1), 0.0)
                result.extra_metrics[f"{name}_best_available_action_eur_per_day"] = float(best.sum() / (within.sum() / _HOURS))
        if self._settlement_impact == _LABEL_K:
            uplift = np.sum(np.where(np.array(action_masks).T, split.test_df.loc[paired, _LABELS], 0), axis=1)
            native_pnl = np.concatenate([replay.actual_pnl for replay in self._replays.values()])
            if not np.allclose(np.asarray(result.hourly_results["pnl_eur"]) - native_pnl, uplift, rtol=0, atol=1e-8):
                raise ValueError("Selected marginal-action labels disagree with the canonical K=0.02 replay.")
        return result


def _archives(panel: Path, official: Path, feeds: Path, end: pd.Timestamp, out: Path, experiment: MarginalExperiment):
    columns = [*trading._FEATURES[:-1], "da", "settlement", "team_mwh"]
    frame = pd.read_parquet(panel, columns=columns).sort_index()
    if not isinstance(frame.index, pd.DatetimeIndex) or str(frame.index.tz) != "UTC" or not frame.index.is_unique:
        raise ValueError("The forecast panel requires a unique UTC hourly index.")
    hours = pd.date_range(_R3, end, inclusive="left", freq="h", unit=frame.index.unit)
    test, replays, receipts = trading._prepare_cached(frame.reindex(hours), official, feeds, out)
    paired, source_books, audit = {}, {}, []
    test[_MIN_ORDER] = 1 / execution._VOLUME_TICKS
    round_ids = set()
    for (day, rows), receipt in zip(test.groupby(test.index.normalize(), sort=False), receipts, strict=True):
        day_id = str(day.date())
        entry = {"day": day_id, "receipt": receipt, "round_id": None, "reason": None}
        try:
            if day not in replays:
                raise ValueError(receipt["reason"] or "Receipt and auction parity unavailable.")
            if not rows[["buy_cap", "sell_cap"]].eq(_CAP).all().all():
                raise ValueError("Expected 180 MW for both sides on every opening product.")
            if rows["gate_utc"].isna().any() or rows["gate_utc"].nunique() != 1:
                raise ValueError("Expected one gate time across all opening products.")
            if not np.isfinite(rows[["da_hat", "settlement_hat"]].to_numpy(dtype=float)).all():
                raise ValueError("The clean auction and settlement forecasts are incomplete.")
            round_id, orders = _actual_orders(rows, replays[day], official)
            if round_id in round_ids:
                raise ValueError(f"Duplicate archived round ID {round_id}.")
            raw = trading._read(official / f"{day_id}.json.gz")
            limits = raw["brief"]["order_constraints"]
            minimum = float(limits.get("min_order_volume_mw", 1 / execution._VOLUME_TICKS))
            if not np.isfinite(minimum) or minimum < 0:
                raise ValueError("Invalid brief minimum order size.")
            entry["round_id"] = round_id
            round_ids.add(round_id)
            test.loc[rows.index, _MIN_ORDER] = minimum
            paired[day] = replays[day]
            source_books[day_id] = orders
        except (KeyError, OSError, TypeError, ValueError) as error:
            entry["reason"] = str(error)
        audit.append(entry)
    _write_json(out / f"{experiment.name}_audit.json", {"days": audit})
    if not paired:
        raise ValueError("No 180 MW dates passed book and receipt parity.")
    actions, fields = _actual_actions(test.loc[test.index.normalize().isin(paired)], source_books)
    test = test.join(actions.reindex(test.index, fill_value=0))
    return test, paired, audit, fields


def evaluate(panel: Path, official: Path, feeds: Path, runs: Path, out: Path, *,
             start: str, stop: str, break_at: str | None = None, label_cache: Path | None = None,
             experiment: MarginalExperiment = _DEFAULT_EXPERIMENT) -> dict:
    first, end = pd.to_datetime([start, stop], utc=True)
    if first < _R3 or first >= end or any(stamp != stamp.normalize() for stamp in (first, end)):
        raise ValueError("Use ordered UTC delivery dates in the Round 3 180 MW phase.")
    windows = {"all": (first, end)}
    if break_at is not None:
        split_day = pd.to_datetime(break_at, utc=True)
        if not first < split_day < end or split_day != split_day.normalize():
            raise ValueError("The UTC window break must be inside the scored range.")
        windows |= {"initial": (first, split_day), "latest": (split_day, end)}
    out.mkdir(parents=True, exist_ok=True)
    label_filename = "marginal_action_labels.json" if experiment is _DEFAULT_EXPERIMENT else f"{experiment.name}_labels.json"
    labels_path = out / label_filename if label_cache is None else label_cache
    labels_path.parent.mkdir(parents=True, exist_ok=True)
    history, all_paired, audit, fields = _archives(panel, official, feeds, end, out, experiment)
    paired = {day: replay for day, replay in all_paired.items() if day >= first}
    if not paired:
        raise ValueError("No requested dates passed the as-played book audit.")
    history = history.join(_make_labels(history, all_paired, fields, labels_path, experiment))
    train, test = history.loc[history.index < first], history.loc[history.index >= first]
    periods = [day.strftime("%Y-%m-%d") for day in paired]
    phase = f"{experiment.name}_as_played_{first:%Y%m%d}_{end:%Y%m%d}"
    note = f"grid-{experiment.name.replace('_', '-')}"
    options = {"zone": "dev", "runs_dir": runs, "check_causality": True}
    receipt, _ = run_evaluation(
        trading._TradingProblem(train, test, paired, phase, 0., True, {}, True),
        trading._ReceiptReference(), note=f"{note}:actual-receipts", **options,
    )
    _paired(receipt, periods, runs)

    policy, cache, scenarios = _MarginalPolicy(fields, experiment), {}, {}
    variants = {
        "book": {"marginal_book": True},
        "auction": {"marginal_book": True, "clean_auction": True},
        "edge": {"marginal_book": True, "clean_auction": True, "clean_settlement": True},
    }
    for impact in trading._SCENARIOS:
        problem = _MarginalReplay(train, test, paired, phase, impact, False, cache, False,
                                  fields=fields, windows=windows, experiment=experiment)
        native, _ = run_evaluation(
            problem, policy, baseline_run_id=receipt.run_id, note=f"{note}:as-played:K={impact:g}", **options,
        )
        problem.include_hindsight_ceiling = False
        _paired(native, periods, runs)
        if (native.period_scores != receipt.period_scores or not native.gate["identical"] or
                native.extra_metrics["changed_book_hours"] != 0):
            raise ValueError("Native orders fail exact receipt parity.")
        scenario = {"native_vs_receipts": _pnl_evidence(native, receipt)}
        prior_config = None
        for variant, flags in variants.items():
            baselines = {"native": native}
            if prior_config is not None:
                prior_name, prior_run = prior_config
                baselines[prior_name] = prior_run
            comparisons, last = {}, None
            for name, baseline in baselines.items():
                result, _ = run_evaluation(
                    problem, policy, params=flags, baseline_run_id=baseline.run_id,
                    note=f"{note}:{variant}-vs-{name}:K={impact:g}", **options,
                )
                _paired(result, periods, runs)
                if last is not None and result.period_scores != last.period_scores:
                    raise ValueError(f"{variant} produced different daily PnL against paired baseline arms.")
                last = result
                evidence = _evidence(result, baseline)
                gains = pd.Series(evidence["daily_delta_eur"])
                dates = pd.to_datetime(gains.index, utc=True)
                evidence["by_window"] = {
                    label: {**_trimmed_window(gains.loc[(dates >= lo) & (dates < hi)]),
                            "activity": {key.removeprefix(f"{label}_"): value for key, value in result.extra_metrics.items()
                                         if key.startswith(f"{label}_")}}
                    for label, (lo, hi) in windows.items()
                }
                comparisons[name] = evidence
            scenario[variant] = comparisons
            prior_config = variant, last
        scenarios[str(impact)] = scenario

    report = {
        "book_source": "as_played",
        "mechanic": experiment.mechanic,
        "action_descriptions": experiment.action_descriptions,
        "hindsight_ceiling": ("Best achieved historical alternative per product, including hold, at K=0.02. "
                              "This hindsight upper bound is limited to the registered actions."
                              if experiment.hindsight_ceiling else None),
        "training_label_impact_k": _LABEL_K,
        "historical_labels_sha256": _digest(labels_path),
        "sources": _sources(panel, None, official),
        "windows": {name: {"start_utc": lo.isoformat(), "stop_utc_exclusive": hi.isoformat()}
                    for name, (lo, hi) in windows.items()},
        "coverage": {"requested_days": int((end - first).days), "paired_days": len(paired), "paired_hours": len(paired) * _HOURS,
                     "warmup_start_utc": _R3.isoformat(), "warmup_paired_days": len(all_paired) - len(paired),
                     "excluded_days": [day for day in audit if day["reason"] is not None]},
        "actual_receipts": _pnl_evidence(receipt),
        "flags_by_arm": {"native": {}, **variants},
        "scenarios": scenarios,
    }
    _write_json(out / f"{experiment.name}.json", report)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("panel", "official", "feeds", "runs", "out"):
        parser.add_argument(f"--{flag}", type=Path, required=True)
    parser.add_argument("--start", required=True)
    parser.add_argument("--stop", required=True, help="Exclusive UTC delivery date.")
    parser.add_argument("--break-at", help="First UTC date in the second diagnostic window.")
    parser.add_argument("--label-cache", type=Path, help="Shared verified cash-uplift label cache for chronological windows.")
    args = parser.parse_args()
    evaluate(args.panel, args.official, args.feeds, args.runs, args.out, start=args.start, stop=args.stop,
             break_at=args.break_at, label_cache=args.label_cache)


if __name__ == "__main__":
    main()
