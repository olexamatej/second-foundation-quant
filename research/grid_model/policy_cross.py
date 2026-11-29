"""Cross two frozen forecast sources with two fixed execution policies on the extension."""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

from research.grid_model import recenter, trading
from research.grid_model.execution import reclear_hour
from research.grid_model.extension_eval import _PHASE, _START, _STOP, _admit_pinned, _phase_caps
from research.grid_model.study import _digest, _read_json, _write_json
from sf_harness.core import EvaluationOutput, compute_data_fingerprint
from research.grid_model.transfer import PINNED_ORIGIN
from sf_harness.evaluator import run_evaluation
from sf_harness.stats import diebold_mariano_gain
from sf_harness.store import load_summary


_K = 0.02
_HOURS = 24


class _PinnedLadder:
    name = "grid_extension_hybrid_forecast_pinned_ladder"
    DEFAULTS = {}

    def __init__(self, max_orders: int) -> None:
        self.max_orders = max_orders

    def fit_predict(self, split, params) -> np.ndarray:
        orders = np.zeros((len(split.test_df), self.max_orders, 3))
        for i, row in enumerate(split.test_df.itertuples()):
            da, spread = row.da_hat, row.settlement_hat - row.da_hat
            if not np.isfinite([da, spread]).all() or row.price_floor > row.price_cap:
                continue
            cap = row.buy_cap if spread > 0 else row.sell_cap
            n = min(self.max_orders, int(row.max_orders_per_side_per_product) or 1)
            orders_for_hour = recenter._pinned_orders(row.Index, da, spread, cap, n, row.price_floor, row.price_cap)
            for j, order in enumerate(orders_for_hour):
                orders[i, j] = 1 if order["side"] == "buy" else -1, order["price_eur_mwh"], order["volume_mw"]
        return orders


class _LadderReplay(trading._TradingProblem):
    """Score planned multi-order ladders with the extension's original auction model."""

    def score(self, split, predictions: np.ndarray) -> EvaluationOutput:
        if predictions.ndim != 3 or predictions.shape[0] != len(split.test_df) or predictions.shape[2] != 3:
            raise ValueError("Expected ordered ladders with side, price and volume for each product")
        if not np.isfinite(predictions).all() or (predictions[:, :, 2] < 0).any():
            raise ValueError("Pinned policy must produce finite orders with nonnegative MW")
        periods, fingerprints, market, details = [], [], [], []
        for i, day in enumerate(split.test_df.index[::_HOURS]):
            replay = self._replays.get(day)
            if replay is None:
                continue
            plans = predictions[i * _HOURS:(i + 1) * _HOURS]
            key = day, plans.tobytes()
            if key not in self._cache:
                da, filled = np.empty(_HOURS), np.empty(_HOURS)
                for hour, (curve, old, plan) in enumerate(zip(replay.curves, replay.old_orders, plans, strict=True)):
                    book = [
                        {"side": "buy" if side == 1 else "sell", "price_eur_mwh": float(price), "volume_mw": float(volume)}
                        for side, price, volume in plan if volume > 0
                    ]
                    da[hour], filled[hour] = reclear_hour(curve, old, book)
                same_level = np.isclose(da, replay.da, atol=0.00005 + 1e-9, rtol=0)
                da[same_level] = replay.da[same_level]
                self._cache[key] = da, filled
            da, filled = self._cache[key]
            settlement = replay.settlement - self._settlement_impact * (filled - replay.actual_mwh)
            pnl = np.where(filled == 0, 0, filled * (settlement - da))
            if not np.isfinite(pnl).all():
                raise ValueError(f"Nonfinite exact re-cleared PnL on {day.date()}")
            periods.append(day.strftime("%Y-%m-%d"))
            fingerprints.append(replay.fingerprint)
            market.append(np.stack([replay.da, replay.settlement, replay.actual_mwh, replay.actual_pnl]))
            details.append(np.stack([pnl, da, settlement, filled]))

        hourly = np.concatenate(details, axis=1)
        daily = np.array([day[0].sum() for day in details])
        fingerprint = compute_data_fingerprint(self.name, split.zone, periods, np.asarray(market),
                                               {"curves_and_books": fingerprints})
        return EvaluationOutput(
            self.metric_name, self.higher_is_better, periods, daily, fingerprint,
            extra_metrics={"paired_hours": hourly.shape[1], "incremental_rt_impact_eur_mwh_per_mw": self._settlement_impact},
            timestamps=[f"{day}T{h:02d}:00:00Z" for day in periods for h in range(_HOURS)],
            hourly_results=dict(zip(("pnl_eur", "da", "settlement", "filled_mwh"), hourly.tolist(), strict=True)),
        )


def _array(summary: dict) -> np.ndarray:
    return np.asarray(summary["period_scores"], dtype=float)


def _arm(summary: dict, caps: dict[str, str]) -> dict:
    pnl = _array(summary)
    equity = np.r_[0.0, pnl.cumsum()]
    std = pnl.std(ddof=1)
    grouped = pd.Series(pnl, index=[caps[day] for day in summary["period_ids"]]).groupby(level=0, sort=False)
    return {
        "run_id": summary["run_id"],
        "total_pnl_eur": float(pnl.sum()),
        "pnl_eur_day": float(pnl.mean()),
        "daily_std_eur": float(std),
        "annualized_daily_pnl_sharpe": float(np.sqrt(365) * pnl.mean() / std) if std > 0 else None,
        "max_drawdown_eur": float(np.max(np.maximum.accumulate(equity) - equity)),
        "by_actual_cap": {cap: {"days": int(len(group)), "pnl_eur_day": float(group.mean())} for cap, group in grouped},
    }


def _delta_stats(values: pd.Series) -> dict:
    trimmed = values.drop(values.nlargest(5).index)
    return {
        "days": len(values),
        "total_delta_eur": float(values.sum()),
        "delta_eur_day": float(values.mean()),
        "paired_t": float(diebold_mariano_gain(values.to_numpy(dtype=float), h=1)[0]) if len(values) > 1 else None,
        "delta_ex_top5_eur_day": float(trimmed.mean()) if len(trimmed) else None,
    }


def _effect(values: np.ndarray, periods: list[str], caps: dict[str, str], **evidence) -> dict:
    gain = pd.Series(values, index=periods)
    monthly = gain.groupby(gain.index.str[:7]).sum()
    groups = pd.Index([caps[day] for day in periods])
    return {
        **_delta_stats(gain), **evidence,
        "daily_delta_eur": gain.to_dict(),
        "positive_months": int((monthly > 0).sum()),
        "negative_months": int((monthly < 0).sum()),
        "by_actual_cap": {cap: _delta_stats(series) for cap, series in gain.groupby(groups, sort=False)},
    }


def _cross_arm(problem, strategy, params: dict, original: dict, hybrid: dict, runs_dir: Path) -> tuple[dict, dict]:
    runs = []
    for baseline in (original, hybrid):
        summary, _ = run_evaluation(
            problem, strategy, params=params, baseline_run_id=baseline["run_id"], check_causality=True,
            runs_dir=runs_dir, note=f"grid-policy-cross:incremental-rt-K={_K:g}",
        )
        run = load_summary(summary.run_id, runs_dir=runs_dir)
        if not run["causality_checked"] or run["period_ids"] != original["period_ids"]:
            raise ValueError("Crossed arm did not pass the common causality and delivery-day checks")
        runs.append(run)
    if runs[0]["period_scores"] != runs[1]["period_scores"]:
        raise ValueError("Crossed arm order results changed across baselines")
    return runs[0], runs[1]


def evaluate_cross(extension_dir: Path, official: Path, feeds: Path, runs_dir: Path, outdir: Path) -> dict:
    extension = _read_json(extension_dir / "extension.json")
    sources = {
        "clean_predictions": extension_dir / "clean_predictions.parquet",
        "absolute_production_forecasts": extension_dir / "absolute_production_forecasts.parquet",
        "pinned_orders": extension_dir / "pinned_orders.jsonl.gz",
        "source_manifest": official / "manifest.json",
    }
    if any(_digest(path) != extension[f"{name}_sha256"] for name, path in sources.items()):
        raise ValueError("Inputs differ from the verified extension experiment")
    provenance = extension["reconstructed_producer_provenance"]
    settings = provenance["settings"]
    if (extension["pinned_origin"] != PINNED_ORIGIN or settings["night_off_utc"] != list(range(6))
            or settings["size_beta"] != 0.10):
        raise ValueError("Pinned policy settings do not match the verified ladder implementation")
    clean = pd.read_parquet(sources["clean_predictions"])
    producer = pd.read_parquet(sources["absolute_production_forecasts"])
    expected = pd.date_range(pd.Timestamp("2025-07-31", tz="UTC"), _STOP, inclusive="left", freq="h").as_unit("ns")
    if not clean.index.as_unit("ns").equals(expected) or not producer.index.as_unit("ns").equals(expected):
        raise ValueError("Crossed execution requires the verified original and extension forecast grid")
    producer.index = clean.index
    if not np.isfinite(producer[["da", "settlement", "spread_hat"]].to_numpy(dtype=float)).all():
        raise ValueError("Pinned price forecast tape must be complete for the fixed book calibration")
    if not np.allclose(producer["settlement"], producer["da"] + producer["spread_hat"], atol=1e-9, rtol=0):
        raise ValueError("Pinned DA and absolute settlement do not reconstruct its spread tape")
    raw_orders = recenter._index_order_tape(sources["pinned_orders"])
    orders = [{"day": day, "orders": book} for day, book in raw_orders.items()]
    outdir.mkdir(parents=True, exist_ok=True)
    prior = clean.index < _START
    test, replays, _ = trading._prepare_cached(clean.loc[~prior], official, feeds, outdir)
    pinned, common, audit = _admit_pinned(test, producer, orders, replays)
    want = pd.date_range(_START, _STOP, inclusive="left", freq="D").strftime("%Y-%m-%d").tolist()
    if [day.strftime("%Y-%m-%d") for day in common] != want:
        raise ValueError(f"Cross cannot pair all 107 dates: {Counter(row['reason'] for row in audit)}")
    original_side_cap = np.where(pinned["incumbent_spread_center"] > 0, pinned["buy_cap"], pinned["sell_cap"])
    if not np.array_equal(original_side_cap, pinned["ladder_cap_mw"].to_numpy(dtype=float)):
        raise ValueError("Captured pinned ladder caps differ from actual directional brief caps")
    caps, coverage = _phase_caps(test, common)

    diagonal = extension["portfolio"]["scenarios"][str(_K)]
    a = load_summary(diagonal["pinned_vs_receipts"]["run_id"], runs_dir=runs_dir)
    d = load_summary(diagonal["hybrid"]["pinned_selector"]["run_id"], runs_dir=runs_dir)
    if (a["period_ids"] != want or d["period_ids"] != want or a["data_fingerprint"] != d["data_fingerprint"]
            or d["gate"]["baseline_run_id"] != a["run_id"]):
        raise ValueError("Existing pinned and hybrid diagonals do not match the prespecified comparison")
    for run in (a, d):
        if run["problem"] != f"grid_trading_{_PHASE}" or run["extra_metrics"]["incremental_rt_impact_eur_mwh_per_mw"] != _K:
            raise ValueError("Existing diagonal uses a different scorer or settlement-impact scenario")

    train = clean.loc[prior, [*trading._FEATURES[:-1], "da", "settlement"]].copy()
    train[trading._COUNT] = 0.0  # Training contributes prices, forecasts and timestamps to residual calibration.
    train[trading._TIME] = train.index
    prod_train = train.assign(da_hat=producer["da"], settlement_hat=producer["settlement"])
    prod_test = test.assign(da_hat=producer["da"], settlement_hat=producer["settlement"])
    hybrid_test = test.assign(settlement_hat=producer["settlement"])
    b_problem = _LadderReplay(train, hybrid_test, common, _PHASE, _K, False, {}, False)
    b, b_vs_d = _cross_arm(b_problem, _PinnedLadder(int(test[trading._COUNT].max())), {}, a, d, runs_dir)
    c_problem = trading._TradingProblem(prod_train, prod_test, common, _PHASE, _K, False, {}, False)
    c, c_vs_d = _cross_arm(c_problem, trading.FrozenTradingPolicy("grid_extension_production_forecast_paired_error"),
                          {"paired_error_book": True}, a, d, runs_dir)

    p_a, p_b, p_c, p_d = map(_array, (a, b, c, d))
    effects = {
        "forecast_change_on_pinned_ladder": _effect(p_b - p_a, want, caps, run_id=b["run_id"], baseline_run_id=a["run_id"], gate=b["gate"]),
        "policy_change_on_production_forecasts": _effect(p_c - p_a, want, caps, run_id=c["run_id"], baseline_run_id=a["run_id"], gate=c["gate"]),
        "forecast_change_on_paired_error": _effect(p_d - p_c, want, caps, run_id=d["run_id"], baseline_run_id=c["run_id"], reverse_gate_run_id=c_vs_d["run_id"], reverse_gate=c_vs_d["gate"]),
        "policy_change_on_hybrid_forecasts": _effect(p_d - p_b, want, caps, run_id=d["run_id"], baseline_run_id=b["run_id"], reverse_gate_run_id=b_vs_d["run_id"], reverse_gate=b_vs_d["gate"]),
        "both_changes": _effect(p_d - p_a, want, caps, run_id=d["run_id"], baseline_run_id=a["run_id"], gate=d["gate"]),
        "interaction": _effect(p_d - p_b - p_c + p_a, want, caps, source_run_ids=[run["run_id"] for run in (a, b, c, d)]),
    }
    report = {
        "window": extension["window"], "incremental_rt_K_eur_mwh_per_mw": _K, "coverage": coverage,
        "pinned_selector": provenance["name"],
        "forecasts": "Hybrid replaces only the absolute DA forecast. Both sources use pinned absolute settlement.",
        "calibration": "Paired-error residual history is chronological and re-expressed using each complete input forecast tape.",
        "interpretation": "Within-policy contrasts measure two frozen replay choices under the same market and impact model. The interaction is the daily difference of those contrasts. Risk metrics describe the paired sample.",
        "arms": {name: _arm(run, caps) for name, run in (
            ("production_pinned_ladder", a), ("hybrid_pinned_ladder", b),
            ("production_paired_error", c), ("hybrid_paired_error", d),
        )},
        "effects": effects,
    }
    _write_json(outdir / "policy_cross.json", report)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("extension-dir", "official", "feeds", "runs-dir"):
        parser.add_argument(f"--{flag}", required=True, type=Path)
    parser.add_argument("--outdir", type=Path)
    args = parser.parse_args()
    evaluate_cross(args.extension_dir, args.official, args.feeds, args.runs_dir,
                   args.outdir or args.extension_dir / "policy-cross")


if __name__ == "__main__":
    main()
