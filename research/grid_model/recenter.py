"""Isolate the DA center by translating verified incumbent limit ladders."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from hashlib import file_digest
import gzip
import json
from pathlib import Path

import numpy as np
import pandas as pd

from research.grid_model.execution import reclear_hour
from research.grid_model.panel import _read
from research.grid_model.trading import (
    _prepare_cached,
    _read_json,
    _summary,
    _write_json,
)
from sf_harness.core import DatasetSplit, EvaluationOutput, compute_data_fingerprint
from sf_harness.evaluator import run_evaluation


_HOURS = 24
_TIME = "delivery_utc"
_CENTER = "incumbent_da_center"
_NEW = "da_hat"
_SPREAD = "incumbent_spread_center"
_CAP = "ladder_cap_mw"
_COUNT = "max_orders_per_side_per_product"
_SCENARIOS = (0.0, 0.0087, 0.02, 0.028)


def _index_trace(path: Path) -> tuple[dict[str, list[dict]], dict]:
    if not path.is_file():
        return {}, {"state": "unavailable", "filename": path.name}
    index = defaultdict(list)
    bad = 0
    with path.open("rb") as compressed:
        digest = file_digest(compressed, "sha256").hexdigest()
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as trace:
        for line in trace:
            if not line.strip():
                continue
            try:
                row = json.loads(line)
                round_id = row.get("round")
                if not round_id or not row.get("utc"):
                    raise ValueError("incomplete trace row")
                index[str(round_id)].append(row)
            except (AttributeError, ValueError, TypeError):
                bad += 1
    return dict(index), {
        "state": "available",
        "filename": path.name,
        "sha256": digest,
        "rounds": len(index),
        "unusable_rows": bad,
    }


def _wall_time(value: str | None) -> pd.Timestamp:
    if not value:
        return pd.NaT
    timestamp = pd.to_datetime(value, errors="coerce")
    if pd.isna(timestamp) or timestamp.tzinfo is None:
        return pd.NaT
    return timestamp.tz_convert("UTC")


def _latest_books(raw: dict, feeds: Path, day: pd.Timestamp) -> dict:
    result = raw.get("book")
    if result is None:
        payload = _read(feeds / f"{day.date()}-book.json.gz")
        result = payload.get("book", payload)
    if result.get("round_id") != raw["release"]["source_round_id"] or result.get("voided_by"):
        raise ValueError("accepted book identity does not match the original release")
    return result


def _linked_center(day: pd.Timestamp, products: pd.DatetimeIndex, raw: dict, final: dict,
                   centers: list[dict], submissions: list[dict], strategy: str | None) -> tuple[np.ndarray, dict]:
    """Require an original round, product grid and authoritative accepted revision."""
    revision = final.get("revision")
    if not revision:
        raise ValueError("final submitted revision is unavailable")
    receipt_accepted = _wall_time(final.get("accepted_at"))
    deadline = _wall_time(raw["brief"].get("submission_deadline"))
    opened = _wall_time(raw["brief"].get("opened_at"))
    acceptance = []
    for log in submissions:
        if log.get("revision") != revision or log.get("dry_run") or log.get("day") != str(day.date()):
            continue
        if log.get("n_orders") != len(final["orders"]) or "submit 422" in str(log.get("error", "")):
            continue
        accepted_logged = _wall_time(log.get("utc"))
        if pd.notna(accepted_logged) and log.get("strategy"):
            acceptance.append((accepted_logged, log["strategy"]))

    if not acceptance and pd.isna(receipt_accepted):
        raise ValueError("no accepted final revision timestamp or matching writer submission log")
    accepted_bound = min(t for t in [receipt_accepted, deadline] if pd.notna(t)) if (
        pd.notna(receipt_accepted) or pd.notna(deadline)
    ) else pd.NaT

    matches = []
    for record in centers:
        if record.get("day") != str(day.date()) or not record.get("aligned") or not record.get("strategy"):
            continue
        if strategy is not None and record["strategy"] != strategy:
            continue
        stamped = _wall_time(record.get("utc"))
        if pd.isna(stamped) or (pd.notna(opened) and stamped < opened):
            continue
        if pd.notna(accepted_bound) and stamped > accepted_bound:
            continue
        if acceptance and not any(stamped <= written and record["strategy"] == label for written, label in acceptance):
            continue
        try:
            grid = pd.DatetimeIndex(pd.to_datetime(record["products"], utc=True, format="mixed"))
            values = np.asarray(record["d_hat"], dtype=float)
        except (KeyError, TypeError, ValueError):
            continue
        if values.shape == (_HOURS,) and np.isfinite(values).all() and grid.equals(products):
            matches.append((values, record))

    if not matches:
        raise ValueError("no aligned ladder center before the matched final submission")
    values, record = matches[0]
    if any(other["strategy"] != record["strategy"] or not np.array_equal(values, value) for value, other in matches[1:]):
        raise ValueError("multiple pre-submission ladder centers disagree for the final revision")
    return values, {
        "strategy": record["strategy"],
        "center_written_at": record["utc"],
        "revision": revision,
        "accepted_evidence": "writer_final_revision" if acceptance else "organizer_accepted_at",
    }


def _shift_book(old: list[dict], shift: float, floor: float, ceiling: float) -> list[dict]:
    result = []
    for order in old:
        limit = float(order["price_eur_mwh"])
        # Accepted prices at a bound hide their unclipped offsets. Preserve
        # that saturation and translate every identifiable interior level.
        if shift != 0.0 and floor < limit < ceiling:
            limit = float(np.clip(round(limit + shift, 4), floor, ceiling))
        result.append({"side": order["side"], "volume_mw": order["volume_mw"], "price_eur_mwh": limit})
    return result


class RecenteredBook:
    """Shift a gate-observed accepted execution only by the forecast difference."""

    name = "grid_reverse_transfer_da_center"
    DEFAULTS = {"new_da_center": False}

    def fit_predict(self, split: DatasetSplit, params: dict) -> np.ndarray:
        if not params["new_da_center"]:
            return np.zeros(len(split.test_df), dtype=float)
        return (split.test_df[_NEW] - split.test_df[_CENTER]).to_numpy(dtype=float)


class _RecenteringProblem:
    name = "grid_reverse_transfer_recenter_confirmation"
    metric_name = "daily_pnl_eur"
    higher_is_better = True
    receipt_diagnostics = True
    feature_cols = [_TIME, _CENTER, _NEW, "price_floor", "price_cap"]

    def __init__(self, frame: pd.DataFrame, replays: dict, impact: float, cache: dict):
        self.frame, self.replays, self.impact, self.cache = frame, replays, impact, cache

    def load_full_data(self, allow_holdout: bool = False) -> pd.DataFrame:
        return self.frame

    def load_split(self, zone: str) -> DatasetSplit:
        if zone != "dev":
            raise ValueError("Archived ladder recentering is a harness dev diagnostic")
        return DatasetSplit(
            zone, self.frame.iloc[:0], self.frame, "settlement", _TIME,
            self.feature_cols, _HOURS,
        )

    def _orders(self, old: list[dict], shift: float, row) -> list[dict]:
        return _shift_book(old, shift, row.price_floor, row.price_cap)

    def _reference_volume(self, day: pd.Timestamp, replay) -> np.ndarray:
        # An unchanged archived ladder should receive zero RT adjustment.
        _, volume = self.cache[(day, np.zeros(_HOURS).tobytes())]
        return volume

    def score(self, split: DatasetSplit, shifts: np.ndarray) -> EvaluationOutput:
        if shifts.shape != (len(split.test_df),) or not np.isfinite(shifts).all():
            raise ValueError("Expected one finite gate-time limit shift per product")
        period_ids, fingerprints, market, traces = [], [], [], []
        for i, (day, rows) in enumerate(split.test_df.groupby(split.test_df.index.normalize(), sort=False)):
            replay = self.replays[day]
            shift = shifts[i * _HOURS:(i + 1) * _HOURS]
            key = day, shift.tobytes()
            if key not in self.cache:
                da, volume = np.empty(_HOURS), np.empty(_HOURS)
                for h, (curve, old, limits) in enumerate(zip(replay.curves, replay.old_orders, rows.itertuples(), strict=True)):
                    relative = self._orders(old, shift[h], limits)
                    da[h], volume[h] = reclear_hour(curve, old, relative)
                    if np.isclose(da[h], replay.da[h], atol=0.00005 + 1e-9, rtol=0):
                        da[h] = replay.da[h]
                self.cache[key] = da, volume
            da, volume = self.cache[key]
            incumbent = self._reference_volume(day, replay)
            settlement = replay.settlement - self.impact * (volume - incumbent)
            pnl = np.where(volume == 0, 0, volume * (settlement - da))
            if not np.isfinite(pnl).all():
                raise ValueError(f"Nonfinite recentered PnL on {day.date()}")
            period_ids.append(day.strftime("%Y-%m-%d"))
            fingerprints.append(replay.fingerprint)
            market.append(np.stack([replay.da, replay.settlement, replay.actual_mwh, replay.actual_pnl]))
            traces.append(np.stack([pnl, da, settlement, volume, replay.actual_pnl]))

        hourly = np.concatenate(traces, axis=1)
        daily = hourly[0].reshape(-1, _HOURS).sum(axis=1)
        metadata = {"paired_hours": float(hourly.shape[1]), "incremental_rt_impact_eur_mwh_per_mw": self.impact}
        if self.receipt_diagnostics:
            metadata["replay_minus_receipt_eur"] = float(np.sum(hourly[0] - hourly[-1]))
        fingerprint = compute_data_fingerprint(
            self.name, split.zone, period_ids, np.asarray(market), {"curves_and_books": fingerprints},
        )
        return EvaluationOutput(
            self.metric_name, self.higher_is_better, period_ids, daily, fingerprint,
            extra_metrics=metadata,
            timestamps=split.test_df.index.strftime("%Y-%m-%dT%H:%M:%SZ").tolist(),
            hourly_results=dict(zip(("pnl_eur", "da", "settlement", "filled_mwh", "receipt_pnl_eur"), hourly.tolist(), strict=True)),
        )


def _pinned_orders(product, d_hat: float, s_hat: float, cap: float, n: int,
                   floor: float, ceiling: float) -> list[dict]:
    """Pure e8c7c4e6 default production ladder and overnight filter."""
    if product.hour < 6 or s_hat == 0 or cap <= 0:
        return []
    k_real = 0.0195
    sign = 1 if s_hat > 0 else -1
    side = "buy" if sign == 1 else "sell"
    absolute_spread = abs(s_hat)
    if n <= 1:
        parts = [(min(cap, absolute_spread / (2 * k_real)), 1, 0.0)]
    else:
        half_q = min(cap, 0.10 * absolute_spread / (2 * k_real)) / 2
        aggressive_n = max(1, round(n / 2))
        offset = 10.0 if absolute_spread < 13.0 else 20.0
        parts = [(half_q, aggressive_n, offset), (half_q, n - aggressive_n, 0.0)]
    orders = []
    for quantity, count, offset in parts:
        tranches = max(1, min(count, int(quantity // 1.0)))
        volume = float(np.floor(quantity / tranches * 1000) / 1000)
        if volume <= 0:
            continue
        for i in range(1, tranches + 1):
            price = d_hat + sign * (absolute_spread - 2 * k_real * (i - 0.5) * quantity / tranches + offset)
            orders.append({
                "delivery_utc": product,
                "side": side,
                "volume_mw": volume,
                "price_eur_mwh": round(float(min(ceiling, max(floor, price))), 2),
            })
    return orders


def _pinned_hour(row, shift: float) -> list[dict]:
    center = row.incumbent_da_center if shift == 0.0 else row.da_hat
    return _pinned_orders(
        row.Index, center, row.incumbent_spread_center, row.ladder_cap_mw,
        int(row.max_orders_per_side_per_product) or 1, row.price_floor, row.price_cap,
    )


class _PinnedRerunProblem(_RecenteringProblem):
    name = "grid_reverse_transfer_pinned_rerun_confirmation"
    receipt_diagnostics = False
    feature_cols = [*_RecenteringProblem.feature_cols, _SPREAD, _CAP, _COUNT]

    def _orders(self, old: list[dict], shift: float, row) -> list[dict]:
        return _pinned_hour(row, shift)

    def _reference_volume(self, day: pd.Timestamp, replay) -> np.ndarray:
        # The observed RT came from the actual team book. Apply the same
        # incremental sensitivity to both synthetic alternatives.
        return replay.actual_mwh


def _signature(orders: list[dict]) -> list[tuple]:
    return sorted((
        pd.to_datetime(order["delivery_utc"], utc=True), order["side"],
        round(float(order["price_eur_mwh"]), 4), round(float(order["volume_mw"]), 3),
    ) for order in orders)


def _index_order_tape(path: Path) -> dict[str, list[dict]]:
    opener = gzip.open if path.suffix == ".gz" else open
    parsed = {}
    with opener(path, "rt", encoding="utf-8") as source:
        for line in source:
            if not line.strip():
                continue
            row = json.loads(line)
            if row["day"] in parsed:
                raise ValueError(f"Duplicate synthetic production order book on {row['day']}")
            parsed[row["day"]] = row["orders"]
    return parsed


def evaluate_recenter(frame: pd.DataFrame, official: Path, feeds: Path, outdir: Path,
                      runs_dir: Path, selection_days: int, center_trace: Path, submission_trace: Path,
                      *, strategy: str | None = None) -> dict:
    """Audit and conditionally evaluate reverse transfer on the frozen later dates."""
    centers, center_source = _index_trace(center_trace)
    submissions, submission_source = _index_trace(submission_trace)
    cutoff = frame.index[0].normalize() + pd.Timedelta(days=selection_days)
    report = {
        "kind": "observed accepted-book DA limit recentering",
        "strategy_filter": strategy,
        "confirmation_start_utc": cutoff.isoformat(),
        "confirmation_stop_utc_exclusive": (frame.index[-1] + pd.Timedelta(hours=1)).isoformat(),
        "center_source": center_source,
        "submission_source": submission_source,
        "scenarios": {},
    }
    outdir.mkdir(parents=True, exist_ok=True)
    if not centers:
        report["status"] = "no linked decision-time final ladder center archive"
        report["coverage"] = {"paired": 0, "excluded": int((frame.index >= cutoff).sum()) // _HOURS}
        _write_json(outdir / "reverse_transfer.json", report)
        return report

    eligible = []
    audit = []
    _, replays, _ = _prepare_cached(frame, official, feeds, outdir)
    confirmation = frame.loc[frame.index >= cutoff]
    for day, rows in confirmation.groupby(confirmation.index.normalize(), sort=False):
        entry = {"day": day.strftime("%Y-%m-%d"), "status": "excluded"}
        try:
            if day not in replays:
                raise ValueError("whole-day incumbent auction parity unavailable")
            raw = _read(official / f"{day.date()}.json.gz")
            round_id = raw["release"]["source_round_id"]
            if round_id not in centers:
                raise ValueError("no forecast-center trace for the original round")
            if not np.isfinite(rows[_NEW].to_numpy(dtype=float)).all():
                raise ValueError("the frozen DA forecast is incomplete")
            final = _latest_books(raw, feeds, day)
            values, source = _linked_center(day, rows.index, raw, final, centers[round_id], submissions.get(round_id, []), strategy)
        except (FileNotFoundError, KeyError, TypeError, ValueError) as exc:
            entry["reason"] = str(exc)
        else:
            eligible.append(rows[["price_floor", "price_cap", "settlement", _NEW]].assign(**{_CENTER: values, _TIME: rows.index}))
            entry.update(status="paired", **source)
        audit.append(entry)
    pd.DataFrame(audit).to_csv(outdir / "reverse_transfer_audit.csv", index=False)
    report["coverage"] = dict(Counter(row["status"] for row in audit))
    report["strategy_days"] = dict(Counter(row["strategy"] for row in audit if row["status"] == "paired"))
    if len(eligible) < 2:
        report["status"] = "insufficient authentic whole-day overlap for a paired evaluation"
        _write_json(outdir / "reverse_transfer.json", report)
        return report

    sample = pd.concat(eligible)
    cache = {}
    model = RecenteredBook()
    reference, _ = run_evaluation(
        _RecenteringProblem(sample, replays, 0.0, cache), model, zone="dev", runs_dir=runs_dir,
        note="grid-reverse-transfer:accepted-ladder",
    )
    report["incumbent"] = _summary(reference)
    for impact in _SCENARIOS:
        result, _ = run_evaluation(
            _RecenteringProblem(sample, replays, impact, cache), model,
            params={"new_da_center": True}, baseline_run_id=reference.run_id,
            zone="dev", runs_dir=runs_dir, note=f"grid-reverse-transfer:new-DA-center:incremental-rt-K={impact:g}",
        )
        report["scenarios"][str(impact)] = _summary(result, reference)
    report["status"] = "evaluated"
    _write_json(outdir / "reverse_transfer.json", report)
    return report


def evaluate_pinned_rerun(frame: pd.DataFrame, official: Path, feeds: Path, outdir: Path,
                          runs_dir: Path, selection_days: int, forecasts_path: Path, orders_path: Path) -> dict:
    """Swap one DA center in the pinned selector after reproducing its original rerun book."""
    production = pd.read_parquet(forecasts_path)
    if not isinstance(production.index, pd.DatetimeIndex) or production.index.has_duplicates:
        raise ValueError("Pinned forecasts require unique UTC product timestamps")
    production.index = pd.to_datetime(production.index, utc=True)
    production = production[["da", "spread_hat", _CAP]].rename(columns={"da": _CENTER, "spread_hat": _SPREAD})
    source = {}
    for label, path in (("forecasts", forecasts_path), ("orders", orders_path)):
        with path.open("rb") as file:
            source[label] = {"filename": path.name, "sha256": file_digest(file, "sha256").hexdigest()}
    provenance_path = forecasts_path.with_name("production_provenance.json")
    provenance = _read_json(provenance_path)
    if any(provenance[f"production_{label}_sha256"] != data["sha256"] for label, data in source.items()):
        raise ValueError("Pinned selector inputs differ from the recorded provenance hashes")
    if provenance["settings"]["night_off_utc"] != list(range(6)) or provenance["settings"]["size_beta"] != 0.10:
        raise ValueError("Pinned selector night-off or sizing settings differ from the audited ladder")
    expected_orders = _index_order_tape(orders_path)
    predictors, replays, _ = _prepare_cached(frame, official, feeds, outdir)
    cutoff = frame.index[0].normalize() + pd.Timedelta(days=selection_days)
    columns = ["price_floor", "price_cap", "settlement", _NEW, _COUNT]
    query = predictors.loc[cutoff:, columns].join(production, how="left")
    query[_TIME] = query.index

    audit, admitted = [], []
    for day, rows in query.groupby(query.index.normalize(), sort=False):
        key = day.strftime("%Y-%m-%d")
        entry = {"day": key, "status": "excluded"}
        if day not in replays:
            entry["reason"] = "whole-day incumbent auction parity unavailable"
        elif key not in expected_orders:
            entry["reason"] = "exact pinned synthetic book unavailable"
        elif not np.isfinite(rows[[_CENTER, _NEW, _SPREAD, _CAP, _COUNT]].to_numpy(dtype=float)).all():
            entry["reason"] = "incomplete gate-time pinned ladder inputs"
        else:
            recreated = [order for row in rows.itertuples() for order in _pinned_hour(row, 0.0)]
            if _signature(recreated) != _signature(expected_orders[key]):
                entry["reason"] = "pinned default ladder does not reproduce synthetic baseline book"
                entry["recreated_orders"] = len(recreated)
                entry["pinned_orders"] = len(expected_orders[key])
            else:
                admitted.append(rows)
                entry["status"] = "paired"
        audit.append(entry)
    pd.DataFrame(audit).to_csv(outdir / "reverse_transfer_rerun_audit.csv", index=False)
    report = {
        "kind": "controlled rerun of pinned default selector with only the DA price center replaced",
        "pinned_origin": "e8c7c4e6",
        "pinned_selector": provenance["name"],
        "confirmation_start_utc": cutoff.isoformat(),
        "confirmation_stop_utc_exclusive": (frame.index[-1] + pd.Timedelta(hours=1)).isoformat(),
        "sources": source,
        "pinned_archive": provenance["archive"],
        "replay_configuration": provenance["configuration"],
        "settlement_sensitivity": "Both synthetic books use RT observed minus K times the change from actual net MW.",
        "coverage": dict(Counter(entry["status"] for entry in audit)),
        "exclusions": dict(Counter(entry["reason"] for entry in audit if "reason" in entry)),
        "scenarios": {},
    }
    if len(admitted) < 2:
        report["status"] = "insufficient whole-day pinned order and receipt parity for paired evaluation"
    else:
        sample = pd.concat(admitted)
        cache = {}
        model = RecenteredBook()
        for impact in _SCENARIOS:
            problem = _PinnedRerunProblem(sample, replays, impact, cache)
            baseline, _ = run_evaluation(
                problem, model, zone="dev", runs_dir=runs_dir,
                note=f"grid-reverse-transfer:pinned-rerun:incremental-rt-K={impact:g}",
            )
            result, _ = run_evaluation(
                problem, model, zone="dev", runs_dir=runs_dir, baseline_run_id=baseline.run_id,
                params={"new_da_center": True},
                note=f"grid-reverse-transfer:pinned-rerun-new-DA:incremental-rt-K={impact:g}",
            )
            report["scenarios"][str(impact)] = {"pinned": _summary(baseline), "new_da": _summary(result, baseline)}
        report["status"] = "evaluated"
    _write_json(outdir / "reverse_transfer_rerun.json", report)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--study-dir", type=Path, required=True)
    parser.add_argument("--official", type=Path, required=True)
    parser.add_argument("--feeds", type=Path, required=True)
    parser.add_argument("--runs-dir", type=Path, required=True)
    parser.add_argument("--center-trace", type=Path, default=Path("runs/live/shat_final.jsonl"))
    parser.add_argument("--submission-trace", type=Path, default=Path("runs/live/bot.jsonl"))
    parser.add_argument("--strategy", help="Require this exact runtime selector label")
    parser.add_argument("--pinned-forecasts", type=Path, help="Verified pinned selector's causal ladder inputs")
    parser.add_argument("--pinned-orders", type=Path, help="Corresponding exact pinned synthetic books")
    args = parser.parse_args()
    if (args.pinned_forecasts is None) != (args.pinned_orders is None):
        parser.error("--pinned-forecasts and --pinned-orders must be supplied together")
    frozen = _read_json(args.study_dir / "frozen.json")
    metadata = _read_json(args.study_dir / "panel_predictions.json")
    forecasts = args.study_dir / "panel_predictions.parquet"
    with forecasts.open("rb") as file:
        digest = file_digest(file, "sha256").hexdigest()
    if metadata["key"] != frozen or metadata["sha256"] != digest:
        raise ValueError("Frozen walk-forward forecast artifact did not verify")
    frame = pd.read_parquet(forecasts)
    evaluate_recenter(
        frame, args.official, args.feeds, args.study_dir,
        args.runs_dir, frozen["selection_days"], args.center_trace, args.submission_trace, strategy=args.strategy,
    )
    if args.pinned_forecasts is not None:
        evaluate_pinned_rerun(
            frame, args.official, args.feeds, args.study_dir, args.runs_dir,
            frozen["selection_days"], args.pinned_forecasts, args.pinned_orders,
        )


if __name__ == "__main__":
    main()
