"""Attribute PnL and filled exposure changes from a saved harness run pair."""

import argparse
import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np

from sf_harness.store import default_runs_dir, load_artifact, load_summary


_HOURS = 24
_FILL_TOLERANCE = 1e-8
_FIELDS = ("filled_mwh", "da", "settlement", "pnl_eur")
_IMPACT_KEY = "incremental_rt_impact_eur_mwh_per_mw"


@dataclass(frozen=True)
class _Replay:
    summary: dict[str, Any]
    fill: np.ndarray
    da: np.ndarray
    settlement: np.ndarray
    pnl: np.ndarray


def _read_replay(run_id: str, runs_dir: Path | None) -> _Replay:
    if "_dev_" not in run_id or Path(run_id).name != run_id:
        raise ValueError("Supply a full dev run ID.")
    root = runs_dir if runs_dir is not None else default_runs_dir()
    for folder in ("summary", "artifacts"):
        if not (root / folder / f"{run_id}.json").is_file():
            raise FileNotFoundError(f"Missing saved {folder} for {run_id} in {root}.")
    summary = load_summary(run_id, runs_dir=root)
    if summary["run_id"] != run_id or summary["zone"] != "dev" or summary["metric_name"] != "daily_pnl_eur":
        raise ValueError(f"Expected the named daily trading PnL run {run_id}.")
    artifact = load_artifact(run_id, runs_dir=root)
    for field in ("run_id", "zone", "metric_name", "data_fingerprint", "period_ids", "period_scores"):
        if artifact[field] != summary[field]:
            raise ValueError(f"Saved summary and artifact disagree on {field} for {run_id}.")
    periods = summary["period_ids"]
    if not periods or periods != sorted(set(periods)) or len(periods) != summary["n_periods"]:
        raise ValueError(f"Invalid saved delivery days for {run_id}.")
    expected = [f"{day}T{hour:02d}:00:00Z" for day in periods for hour in range(_HOURS)]
    if artifact["timestamps"] != expected:
        raise ValueError(f"Invalid hourly grid for {run_id}.")
    fields = [np.asarray(artifact["hourly_results"][field], dtype=float) for field in _FIELDS]
    if any(field.shape != (len(expected),) or not np.isfinite(field).all() for field in fields):
        raise ValueError(f"Invalid hourly replay fields for {run_id}.")
    pnl = fields[-1].reshape(-1, _HOURS).sum(axis=1)
    np.testing.assert_allclose(pnl, summary["period_scores"], rtol=0, atol=1e-7)
    np.testing.assert_allclose(pnl.mean(), summary["mean_score"], rtol=0, atol=1e-6)
    return _Replay(summary, *fields)


def attribute(
    native_run_id: str, candidate_run_id: str, runs_dir: Path | None = None, *, split_at: date | None = None
) -> dict[str, Any]:
    """Compare the same saved market at the same incremental RT impact."""
    native = _read_replay(native_run_id, runs_dir)
    candidate = _read_replay(candidate_run_id, runs_dir)
    periods = native.summary["period_ids"]
    impact = native.summary["extra_metrics"][_IMPACT_KEY]
    if (candidate.summary["period_ids"] != periods
            or candidate.summary["data_fingerprint"] != native.summary["data_fingerprint"]
            or candidate.summary["extra_metrics"][_IMPACT_KEY] != impact):
        raise ValueError("Expected the same deliveries, market fingerprint, and incremental RT impact.")

    fill_change = candidate.fill - native.fill
    pnl_change = candidate.pnl - native.pnl
    native_spread = native.settlement - native.da
    candidate_spread = candidate.settlement - candidate.da
    position_pnl = fill_change * native_spread
    da_pnl = -candidate.fill * (candidate.da - native.da)
    rt_pnl = candidate.fill * (candidate.settlement - native.settlement)
    # As-played artifacts preserve receipt amounts for untouched books.
    native_receipt_difference = native.pnl - native.fill * native_spread
    candidate_receipt_difference = candidate.pnl - candidate.fill * candidate_spread
    receipt_difference = candidate_receipt_difference - native_receipt_difference
    np.testing.assert_allclose(candidate.settlement - native.settlement, -impact * fill_change, rtol=0, atol=1e-8)
    np.testing.assert_allclose(pnl_change, position_pnl + da_pnl + rt_pnl + receipt_difference, rtol=0, atol=1e-7)

    paired_gate = candidate.summary["gate"]
    if paired_gate is not None and paired_gate["baseline_run_id"] == native_run_id:
        np.testing.assert_allclose(pnl_change.sum() / len(periods), paired_gate["raw_delta"], rtol=0, atol=1e-6)
    else:
        paired_gate = None

    changed = np.abs(fill_change) > _FILL_TOLERANCE
    native_size = np.abs(native.fill)
    candidate_size = np.abs(candidate.fill)
    size_change = candidate_size - native_size

    def totals(mask: np.ndarray) -> dict[str, Any]:
        return {
            "hours": int(mask.sum()),
            "native_gross_filled_mwh": float(native_size[mask].sum()),
            "candidate_gross_filled_mwh": float(candidate_size[mask].sum()),
            "gross_filled_change_mwh": float(size_change[mask].sum()),
            "net_filled_change_mwh": float(fill_change[mask].sum()),
            "absolute_hourly_filled_change_mwh": float(np.abs(fill_change[mask]).sum()),
            "net_fill_buy_and_sell_hours": {
                label: {"native": int((mask & (direction * native.fill > _FILL_TOLERANCE)).sum()),
                        "candidate": int((mask & (direction * candidate.fill > _FILL_TOLERANCE)).sum())}
                for label, direction in (("buy", 1), ("sell", -1))
            },
            "pnl_change_eur": float(pnl_change[mask].sum()),
            "position_at_native_spread_eur": float(position_pnl[mask].sum()),
            "da_reclear_eur": float(da_pnl[mask].sum()),
            "incremental_rt_impact_eur": float(rt_pnl[mask].sum()),
            "receipt_reconciliation_eur": float(receipt_difference[mask].sum()),
        }

    def window(mask: np.ndarray) -> dict[str, Any]:
        count = int(mask[::_HOURS].sum())
        return {
            "paired_days": count,
            "pnl_change_eur_per_day": float(pnl_change[mask].sum() / count),
            "all_hours": totals(mask),
            "changed_fill": totals(mask & changed),
            "unchanged_fill": totals(mask & ~changed),
            "increased_absolute_fill": totals(mask & (size_change > _FILL_TOLERANCE)),
            "decreased_absolute_fill": totals(mask & (size_change < -_FILL_TOLERANCE)),
        }

    windows = {"all": window(np.ones_like(changed, dtype=bool))}
    if split_at is not None:
        boundary = split_at.isoformat()
        earlier = np.repeat(np.asarray(periods) < boundary, _HOURS)
        if earlier.all() or not earlier.any():
            raise ValueError("The split date must leave scored days in both windows.")
        windows.update(before_split=window(earlier), from_split=window(~earlier))

    return {
        "native_run_id": native_run_id,
        "candidate_run_id": candidate_run_id,
        "first_delivery_day_utc": periods[0],
        "last_delivery_day_utc": periods[-1],
        "split_at_utc": None if split_at is None else split_at.isoformat(),
        _IMPACT_KEY: impact,
        "data_fingerprint": native.summary["data_fingerprint"],
        "fill_change_tolerance_mwh": _FILL_TOLERANCE,
        "gross_fill_definition": "Sum of hourly absolute net filled MWh.",
        "paired_gate": paired_gate,
        "windows": windows,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--native", required=True, help="Full native dev run ID.")
    parser.add_argument("--candidate", required=True, help="Full candidate dev run ID.")
    parser.add_argument("--runs", type=Path)
    parser.add_argument("--out", type=Path, help="JSON output file. Defaults to stdout.")
    parser.add_argument("--split-at", type=date.fromisoformat, help="First UTC date of the second window.")
    args = parser.parse_args()
    report = attribute(args.native, args.candidate, args.runs, split_at=args.split_at)
    body = json.dumps(report, indent=2, allow_nan=False)
    if args.out is None:
        print(body)
    else:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(body + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
