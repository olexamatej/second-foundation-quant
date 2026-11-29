"""Replay thermal and demand forecast replacements on the pinned production ladder."""

from __future__ import annotations

import argparse
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

from research.grid_model import recenter, trading, transfer
from research.grid_model.curve_transfer import reprice_slot
from research.grid_model.extension_eval import _admit_pinned, _pnl_evidence
from research.grid_model.policy_cross import _LadderReplay, _delta_stats
from research.grid_model.study import _digest, _read_json, _write_json
from sf_harness.evaluator import run_evaluation
from sf_harness.store import load_summary
from sf_harness.strategies.grid_fit import TARGET_HATS, counterfactual_component


_CONTROL = "grid_thermal_demand_pinned_ladder"
_THERMAL = "thermal_available_mw"
_DEMAND = "demand_mw"
_SLOTS = {"thermal": _THERMAL, "demand": _DEMAND}
_SENSITIVITY = {slot: f"{slot}_spread_eur_per_mwh_per_mw" for slot in _SLOTS}
_PRODUCTION_FEATURES = {name: f"pinned_{name}" for name in ("da", "spread_hat", *_SLOTS.values(), *_SENSITIVITY.values())}


def structural_tape(modules: dict, day_frame: pd.DataFrame, gate: pd.Timestamp) -> dict[str, np.ndarray]:
    """Capture gate-censored thermal MW and exact response of the pinned base model to each MW slot."""
    core, v1, v2 = (modules[name] for name in ("_v2_core", "_v1_core", "strategy_v2"))
    cutoff = min(gate.value, int(core.training_arrays()["t"].max()) + 1)
    extras = all(name in day_frame and day_frame[name].notna().all() for name in core.EXTRA_COLS)
    model = core.fitted(cutoff, extras, v2.LAM)
    blended = core.with_da_view(day_frame)
    included = [name for name in core.EXTRA_COLS if name in model["I_names"]]
    features = core.imbalance_features(blended, included)[model["I_names"]].to_numpy()

    thermal_i = tuple(core.TARGETS).index("thermal")
    imbalance = v1.ridge_predict(model["imb"][thermal_i], features)
    thermal = day_frame["thermal_announced_mw"].to_numpy() + 1000 * imbalance
    beta, _, scale = model["final"]
    structural_weight = beta[-1] / scale[-1]
    result = {_THERMAL: thermal}
    for slot, tech in (("thermal", "thermal"), ("demand", "load")):
        i = tuple(core.TARGETS).index(tech)
        result[_SENSITIVITY[slot]] = np.full(len(day_frame), model["c"][i + 1] * structural_weight / 1000)
    return result


def _aligned(values: pd.Series, products: pd.DatetimeIndex, label: str) -> np.ndarray:
    if not isinstance(values.index, pd.DatetimeIndex) or not values.index.is_unique or values.index.tz is None:
        raise ValueError(f"{label} requires uniquely indexed UTC products.")
    aligned = values.index.tz_convert("UTC").as_unit(products.unit).get_indexer(products)
    if (aligned < 0).any():
        raise ValueError(f"{label} is incomplete on the delivery grid.")
    values = values.iloc[aligned].to_numpy(dtype=float)
    if not np.isfinite(values).all():
        raise ValueError(f"{label} is incomplete or nonfinite on the delivery grid.")
    return values


def gate_signals(products: pd.DatetimeIndex, clean_da: pd.Series, production: pd.DataFrame, *,
                 thermal_mw: pd.Series | None = None, demand_mw: pd.Series | None = None,
                 demand_da: pd.Series | None = None, production_da: bool = False) -> pd.DataFrame:
    """Get the separate auction center and the structural trading spread at one gate."""
    if demand_da is not None and (demand_mw is None or production_da):
        raise ValueError("A repriced auction center requires the demand replacement and the clean auction model.")
    auction = production["da"] if production_da else (clean_da if demand_da is None else demand_da)
    center = _aligned(auction, products, "Auction center")
    base_spread = _aligned(production["spread_hat"], products, "Pinned native spread")
    deltas = {}
    for slot, replacement in (("thermal", thermal_mw), ("demand", demand_mw)):
        delta = np.zeros(len(products))
        if replacement is not None:
            original = _aligned(production[_SLOTS[slot]], products, f"Pinned {slot}")
            sensitivity = _aligned(production[_SENSITIVITY[slot]], products, f"{slot.capitalize()} sensitivity")
            delta = (_aligned(replacement, products, f"Replacement {slot}") - original) * sensitivity
        deltas[f"{slot}_spread_delta"] = delta
    spread = base_spread + deltas["thermal_spread_delta"] + deltas["demand_spread_delta"]
    if not np.isfinite(spread).all():
        raise ValueError("The structural spread calculation produced a nonfinite result.")
    return pd.DataFrame({"auction_center": center, "production_spread": base_spread, **deltas,
                         "trading_spread": spread, "implied_settlement": center + spread}, index=products)


def orders_for_gate(brief: dict, clean_da: pd.Series, production: pd.DataFrame, *,
                    thermal_mw: pd.Series | None = None, demand_mw: pd.Series | None = None,
                    demand_da: pd.Series | None = None, production_da: bool = False) -> list[dict]:
    """Create an offline book using the pinned ladder and this original gate's limits."""
    products = pd.DatetimeIndex(pd.to_datetime(brief["products"], utc=True)).as_unit("ns")
    if len(products) != 24 or not products.equals(pd.date_range(products[0].normalize(), periods=24, freq="h", unit="ns")):
        raise ValueError("A pinned ladder day requires all 24 UTC products in order.")
    limits = brief["order_constraints"]
    floor, ceiling = (float(limits[key]) for key in ("price_floor_eur_mwh", "price_cap_eur_mwh"))
    buy, sell = (float(limits.get(f"max_{side}_mw_per_product") or 0.0) for side in ("buy", "sell"))
    requested = limits.get(trading._COUNT)
    count = 1 if requested is None else int(requested)
    if not np.isfinite([floor, ceiling, buy, sell]).all() or floor > ceiling or min(buy, sell, count) < 0:
        raise ValueError("Invalid opening limits for the pinned order ladder.")
    if count == 0:
        return []
    signals = gate_signals(products, clean_da, production, thermal_mw=thermal_mw, demand_mw=demand_mw,
                           demand_da=demand_da, production_da=production_da)
    orders = []
    for product, center, spread in signals[["auction_center", "trading_spread"]].itertuples():
        cap = buy if spread > 0 else sell
        orders.extend(recenter._pinned_orders(product, center, spread, cap, count, floor, ceiling))
    return orders


def reprice_demand_auction(clean: pd.DataFrame, demand_mw: pd.Series, feeds: Path, groups: dict) -> pd.Series:
    """Keep the frozen mature-curve auction rule and propagate the demand forecast through it."""
    demand = pd.Series(_aligned(demand_mw, clean.index, "Demand auction replacement"), index=clean.index)
    query = reprice_slot(clean, feeds, "demand_mw", demand)
    query["demand_hat"] = demand
    for target in ("fossil_cleared_mw", "flex_cleared_mw"):
        query[TARGET_HATS[target]] = counterfactual_component(clean, target, groups[target], query)
    return pd.Series(counterfactual_component(clean, "da", groups["da"], query), index=clean.index, name="demand_da")


class _UpgradeReplay(_LadderReplay):
    def load_split(self, zone):
        split = super().load_split(zone)
        return replace(split, feature_cols=[*split.feature_cols, *_PRODUCTION_FEATURES.values(),
                                            "replacement_thermal", "replacement_demand", "replacement_demand_da"])


class _UpgradePolicy:
    DEFAULTS = {"clean_auction": False, "thermal": False, "demand": False, "demand_auction": False}

    def __init__(self, label: str, max_orders: int) -> None:
        self.name = f"{_CONTROL}_{label}"
        self.max_orders = max_orders

    def fit_predict(self, split, params) -> np.ndarray:
        plans = np.zeros((len(split.test_df), self.max_orders, 3))
        inverse = {value: key for key, value in _PRODUCTION_FEATURES.items()}
        for i, (_, rows) in enumerate(split.test_df.groupby(split.test_df.index.normalize(), sort=False)):
            brief = trading._gate_brief(rows)
            limits = brief["order_constraints"]
            # The future-feature probe can create physically impossible market limits.
            if limits["price_floor_eur_mwh"] > limits["price_cap_eur_mwh"]:
                continue
            limits[trading._COUNT] = min(int(limits[trading._COUNT]), self.max_orders)
            orders = orders_for_gate(
                brief, rows["da_hat"], rows[list(inverse)].rename(columns=inverse),
                thermal_mw=rows["replacement_thermal"] if params["thermal"] else None,
                demand_mw=rows["replacement_demand"] if params["demand"] else None,
                demand_da=rows["replacement_demand_da"] if params["demand_auction"] else None,
                production_da=not params["clean_auction"],
            )
            used = np.zeros(24, dtype=int)
            for order in orders:
                side = 1 if order["side"] == "buy" else -1
                hour = order["delivery_utc"].hour
                plans[24 * i + hour, used[hour]] = side, order["price_eur_mwh"], order["volume_mw"]
                used[hour] += 1
        return plans


def _paired(run, expected: list[str], runs_dir: Path) -> None:
    saved = load_summary(run.run_id, runs_dir=runs_dir)
    if not saved["causality_checked"] or saved["period_ids"] != expected or saved["period_scores"] != run.period_scores:
        raise ValueError(f"{run.run_id} did not reproduce the common causality and pairing checks.")


def _window_stats(gains: pd.Series) -> dict:
    return _delta_stats(gains) if len(gains) else {
        "days": 0, "total_delta_eur": 0.0, "delta_eur_day": None, "paired_t": None, "delta_ex_top5_eur_day": None,
    }


def _gate_example(daily, production, variants, thermal_mw, demand_mw, original_orders, audit, *, paired):
    day = daily.index[0].normalize()
    arm = next(label for label in ("combined", "thermal_only", "demand_only", "clean_auction_control") if label in variants)
    flags = variants[arm]
    example = {
        "delivery_day": day.strftime("%Y-%m-%d"), "gate_utc": pd.Timestamp(daily["gate_utc"].iat[0]).isoformat(),
        "arm": arm, "flags": flags, "paired_for_scoring": paired, "pinned_order_audit": audit,
    }
    try:
        brief = trading._gate_brief(daily)
        kwargs = {"thermal_mw": thermal_mw if flags.get("thermal") else None,
                  "demand_mw": demand_mw if flags.get("demand") else None}
        signals = gate_signals(daily.index, daily["da_hat"], production, **kwargs)
        orders = orders_for_gate(brief, daily["da_hat"], production, **kwargs)
        pinned_signals = gate_signals(daily.index, daily["da_hat"], production, production_da=True)
        pinned_orders = orders_for_gate(brief, daily["da_hat"], production, production_da=True)
    except (KeyError, TypeError, ValueError) as error:
        return {**example, "order_reconstruction_error": str(error)}

    def serialize_orders(book):
        return [{**order, "delivery_utc": pd.Timestamp(order["delivery_utc"]).isoformat()} for order in book]

    def serialize_signals(values):
        return values.assign(delivery_utc=values.index.map(pd.Timestamp.isoformat)).to_dict("records")

    return {
        **example,
        "order_constraints": {name: int(value) if name == trading._COUNT else float(value)
                              for name, value in brief["order_constraints"].items()},
        "orders": serialize_orders(orders), "signals": serialize_signals(signals),
        "pinned_production_orders": serialize_orders(pinned_orders),
        "pinned_production_signals": serialize_signals(pinned_signals),
        "pinned_production_book_matches": (
            None if original_orders is None else recenter._signature(pinned_orders) == recenter._signature(original_orders)
        ),
    }


def evaluate_upgrades(clean: pd.DataFrame, production: pd.DataFrame, thermal_mw: pd.Series | None = None,
                      demand_mw: pd.Series | None = None,
                      *, pinned_orders: Path, official: Path, feeds: Path, runs_dir: Path, outdir: Path,
                      start: str, stop: str, phase: str = "upgrade_fresh", impacts=trading._SCENARIOS,
                      demand_da: pd.Series | None = None, break_at: str | None = None) -> dict:
    """Compare original receipts, exact production, the clean-DA control and isolated or combined upgrades."""
    dates = pd.date_range(start, stop, inclusive="left", freq="D", tz="UTC", unit="ns")
    if dates.empty or any(pd.Timestamp(value) != pd.Timestamp(value).normalize() for value in (start, stop)):
        raise ValueError("The paired window requires UTC delivery dates and an exclusive stop.")
    breaks = None
    end = dates[-1] + pd.Timedelta(days=1)
    if break_at is not None:
        split_day = pd.to_datetime(break_at, utc=True)
        if split_day not in dates[1:]:
            raise ValueError("The window split requires a UTC delivery date after the start and before the exclusive stop.")
        breaks = {"initial": (dates[0], split_day), "latest": (split_day, end)}
    if demand_da is not None and demand_mw is None:
        raise ValueError("The demand-repriced auction requires a qualifying demand forecast.")
    hours = pd.date_range(dates[0], periods=len(dates) * 24, freq="h", unit="ns")
    clean = clean.loc[hours.as_unit(clean.index.unit)]
    production = production.loc[hours.as_unit(production.index.unit)].copy()
    production.index = clean.index
    expected = recenter._index_order_tape(pinned_orders)
    books = [{"day": day, "orders": book} for day, book in expected.items()]
    outdir.mkdir(parents=True, exist_ok=True)
    test, replays, receipt_audit = trading._prepare_cached(clean, official, feeds, outdir)
    pinned, common, pinned_audit = _admit_pinned(test, production, books, replays)
    pinned_ok = {entry["day"]: entry["pinned_book_parity"] for entry in pinned_audit}
    limits = ["buy_cap", "sell_cap", "price_floor", "price_cap", trading._COUNT]
    caps = {}
    day_checks = {}
    for day, daily in pinned.groupby(pinned.index.normalize(), sort=False):
        day_id = str(day.date())
        day_checks[day_id] = None
        if daily[limits].nunique().eq(1).all():
            buy, sell, _, _, count = daily[limits].iloc[0]
            caps[day_id] = f"{buy:g}/{sell:g} MW, {count:g} orders per side"
        if pinned_ok[day_id]:
            try:
                if day_id not in caps:
                    raise ValueError("Opening limit changes within delivery day.")
                directional_cap = np.where(daily["incumbent_spread_center"] > 0, daily["buy_cap"], daily["sell_cap"])
                if not np.array_equal(directional_cap, daily["ladder_cap_mw"].to_numpy()):
                    raise ValueError("Original directional caps disagree with the pinned selector inputs.")
                original = orders_for_gate(trading._gate_brief(daily), daily["da_hat"], production, production_da=True)
                if recenter._signature(original) != recenter._signature(expected[day_id]):
                    raise ValueError("Public gate-order route disagrees with the original pinned selector.")
                day_checks[day_id] = {"parity": True, "reason": None}
            except (KeyError, TypeError, ValueError) as error:
                day_checks[day_id] = {"parity": False, "reason": str(error)}
                common.pop(day, None)

    excluded = [{"day": receipt["day"], "receipt_reason": receipt["reason"], "pinned_reason": producer["reason"],
                 "gate_order_check": day_checks[receipt["day"]]}
                for receipt, producer in zip(receipt_audit, pinned_audit, strict=True)
                if pd.Timestamp(receipt["day"], tz="UTC") not in common]
    _write_json(outdir / "upgrade_execution_audit.json", {"receipts": receipt_audit, "pinned": pinned_audit,
                                                        "gate_order": day_checks, "excluded": excluded})
    if not common:
        raise ValueError(f"No full days passed the receipt and order parity checks. Exclusions: {excluded}")

    test = test.loc[test.index.normalize().isin(common)].copy()
    periods = [day.strftime("%Y-%m-%d") for day in common]
    required = ["da", "spread_hat"]
    if thermal_mw is not None:
        required.extend((_THERMAL, _SENSITIVITY["thermal"]))
    if demand_mw is not None:
        required.extend((_DEMAND, _SENSITIVITY["demand"]))
    if not np.isfinite(production.loc[test.index, required].to_numpy()).all():
        raise ValueError("Required production forecast values are incomplete on the paired delivery grid.")

    for target, values in (("replacement_thermal", thermal_mw), ("replacement_demand", demand_mw),
                           ("replacement_demand_da", demand_da)):
        test[target] = np.nan if values is None else _aligned(values, test.index, target)
    test = test.join(production.reindex(columns=list(_PRODUCTION_FEATURES)).rename(columns=_PRODUCTION_FEATURES))
    max_orders = max(1, int(test[trading._COUNT].max()))
    train = test.iloc[:0]
    options = {"runs_dir": runs_dir, "check_causality": True, "zone": "dev"}
    reference, _ = run_evaluation(
        trading._TradingProblem(train, test, common, phase, 0.0, True, {}, True),
        trading._ReceiptReference(), note="grid-thermal-demand:actual-receipts", **options,
    )
    _paired(reference, periods, runs_dir)
    report = {
        "window": {"start_utc": dates[0].isoformat(), "stop_utc_exclusive": end.isoformat()},
        "pinned_origin": transfer.PINNED_ORIGIN,
        "coverage": {"requested_days": len(dates), "paired_days": len(common), "paired_hours": len(test),
                     "excluded_day_count": len(excluded), "excluded_days": excluded, "cap_by_day": caps},
        "production_orders_sha256": _digest(pinned_orders),
        "actual_receipts": _pnl_evidence(reference),
        "scenarios": {},
    }
    variants = {"clean_auction_control": {"clean_auction": True}}
    if thermal_mw is not None:
        variants["thermal_only"] = {"clean_auction": True, "thermal": True}
    if demand_mw is not None:
        variants["demand_only"] = {"clean_auction": True, "demand": True}
    if thermal_mw is not None and demand_mw is not None:
        variants["combined"] = {"clean_auction": True, "thermal": True, "demand": True}
    if demand_da is not None:
        variants["demand_with_repriced_da"] = {"clean_auction": True, "demand": True, "demand_auction": True}
        if thermal_mw is not None:
            variants["combined_with_repriced_da"] = {**variants["combined"], "demand_auction": True}
    report["flags_by_arm"] = {"pinned_production": {}, **variants}
    if breaks is not None:
        report["comparison_windows"] = {
            name: {"start_utc": first.isoformat(), "stop_utc_exclusive": last.isoformat(),
                   "requested_days": int((last - first).days), "paired_days": sum(first <= day < last for day in common)}
            for name, (first, last) in breaks.items()
        }
    last_day = dates[-1].strftime("%Y-%m-%d")
    example_path = outdir / "upgrade_gate_example.json"
    example = _gate_example(pinned.loc[last_day], production, variants, thermal_mw, demand_mw, expected.get(last_day),
                            day_checks[last_day], paired=dates[-1] in common)
    _write_json(example_path, example)
    report["gate_example"] = {"file": example_path.name, "sha256": _digest(example_path), "delivery_day": last_day,
                              "arm": example["arm"], "complete": "orders" in example}
    cache = {}
    for impact in impacts:
        problem = _UpgradeReplay(train, test, common, phase, impact, False, cache, False)

        def compare(label, flags, baselines):
            comparisons, last = {}, None
            for name, base in baselines.items():
                result, _ = run_evaluation(
                    problem, _UpgradePolicy(label, max_orders), params=flags, baseline_run_id=base.run_id,
                    note=f"grid-thermal-demand:{label}-vs-{name}:incremental-rt-K={impact:g}", **options,
                )
                _paired(result, periods, runs_dir)
                if last is not None and result.period_scores != last.period_scores:
                    raise ValueError(f"{label} produced different daily results against its paired baselines.")
                evidence = _pnl_evidence(result, base)
                gains = pd.Series(evidence["daily_delta_eur"])
                cap_stats = {cap: _delta_stats(group) for cap, group in
                             gains.groupby(pd.Index([caps[day] for day in gains.index]), sort=False)}
                comparisons[name] = {**evidence, "by_actual_cap": cap_stats}
                if breaks is not None:
                    days = pd.to_datetime(gains.index, utc=True)
                    comparisons[name]["by_window"] = {
                        window: _window_stats(gains.loc[(days >= start) & (days < stop)])
                        for window, (start, stop) in breaks.items()
                    }
                last = result
            return last, comparisons

        original, original_evidence = compare("production", {}, {"actual_receipts": reference})
        baselines = {"actual_receipts": reference, "pinned_production": original}
        arms = {"pinned_production": original_evidence}
        controls = {}
        for label, flags in variants.items():
            arm, arms[label] = compare(label, flags, baselines | controls)
            if label == "clean_auction_control":
                controls[label] = arm
        report["scenarios"][str(impact)] = arms
    _write_json(outdir / "upgrade_execution.json", report)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("extension", "production", "official", "feeds", "runs-dir", "outdir"):
        parser.add_argument(f"--{flag}", type=Path, required=True)
    parser.add_argument("--thermal", type=Path)
    parser.add_argument("--demand", type=Path)
    parser.add_argument("--thermal-column", default=_THERMAL)
    parser.add_argument("--demand-column", default=_DEMAND)
    parser.add_argument("--demand-auction-frozen", type=Path, help="Also compare the demand-repriced frozen auction.")
    parser.add_argument("--start", required=True)
    parser.add_argument("--stop", required=True, help="Exclusive UTC delivery date.")
    parser.add_argument("--break-at", help="First UTC delivery date of the second paired comparison window.")
    parser.add_argument("--phase", default="upgrade_fresh")
    args = parser.parse_args()

    extension = _read_json(args.extension / "extension.json")
    clean_path, book_path, reference_path = (args.extension / name for name in (
        "clean_predictions.parquet", "pinned_orders.jsonl.gz", "absolute_production_forecasts.parquet",
    ))
    source_paths = {"clean_predictions": clean_path, "pinned_orders": book_path,
                    "absolute_production_forecasts": reference_path, "source_manifest": args.official / "manifest.json"}
    if extension["pinned_origin"] != transfer.PINNED_ORIGIN or any(
        _digest(path) != extension[f"{key}_sha256"] for key, path in source_paths.items()
    ):
        raise ValueError("Replay inputs differ from the verified pinned extension sources.")
    clean = pd.read_parquet(clean_path)
    production = pd.read_parquet(args.production)
    reference = pd.read_parquet(reference_path)
    for tape in (production, reference):
        tape.index = tape.index.as_unit("ns")
    reference = reference.loc[production.index]
    np.testing.assert_allclose(production[reference.columns], reference, rtol=1e-10, atol=1e-7)
    thermal = None if args.thermal is None else pd.read_parquet(args.thermal, columns=[args.thermal_column])[args.thermal_column]
    demand = None if args.demand is None else pd.read_parquet(args.demand, columns=[args.demand_column])[args.demand_column]
    demand_da = None
    if args.demand_auction_frozen is not None:
        if demand is None:
            raise ValueError("A demand forecast is required for demand auction repricing.")
        if _digest(args.demand_auction_frozen) != extension["frozen_config_sha256"]:
            raise ValueError("Demand auction repricing requires the extension's verified frozen model.")
        demand_da = reprice_demand_auction(clean, demand, args.feeds, _read_json(args.demand_auction_frozen)["groups"])
    evaluate_upgrades(clean, production, thermal, demand, pinned_orders=book_path, official=args.official, feeds=args.feeds,
                      runs_dir=args.runs_dir, outdir=args.outdir, start=args.start, stop=args.stop, phase=args.phase,
                      demand_da=demand_da, break_at=args.break_at)


if __name__ == "__main__":
    main()
