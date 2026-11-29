"""Receipt-anchored EW5 night-jump replay with exchange-cent sensitivity bounds."""

import argparse
from dataclasses import replace
import gzip
import json
from pathlib import Path
import subprocess
from unittest.mock import patch

import numpy as np
import pandas as pd

from research.grid_model import recenter, trading
from research.grid_model.execution import reclear_hour
from research.grid_model.extension_eval import _pnl_evidence
from research.grid_model.spread_veto import _ActualBookReplay
from research.grid_model.study import _digest, _write_json
from research.grid_model.upgrade_execution import _paired, _window_stats
from sf_harness.evaluator import run_evaluation


PIN = "2a9c2b44c8ef4264b597bfe5fba0d05df1b33e7a"
_MARKER = "-rhatu0.6-ew5-nel-8-44"
_HOURS = 24
_NIGHT_HOURS = range(6)


def _read_rows(path: Path) -> list[dict]:
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as source:
        if path.name.removesuffix(".gz").endswith(".json"):
            value = json.load(source)
            if isinstance(value, list):
                return value
            for key in ("settled_receipts", "accepted_submissions", "settled", "rows", "accepted"):
                if isinstance(value.get(key), list):
                    return value[key]
            raise ValueError(f"No writer rows in {path.name}")
        return [json.loads(line) for line in source if line.strip()]


def _verified_source(repo: Path) -> tuple:
    from bot import run, strategy, strategy_rhat_mm, strategy_v2, strategy_v2rs

    for module in (run, strategy, strategy_rhat_mm, strategy_v2, strategy_v2rs):
        path = Path(module.__file__)
        source = subprocess.check_output(["git", "-C", str(repo), "show", f"{PIN}:bot/{path.name}"])
        if path.read_bytes() != source:
            raise ValueError(f"Loaded bot/{path.name} does not match the EW5 source pin.")
    if (strategy.JUMP_MW_PER_Z, strategy.NIGHT_JUMP_MW_PER_Z, strategy.RHAT_UNIFIED_ALPHA) != (80., 40., .60):
        raise ValueError("The loaded selector does not have the registered EW5 settings.")
    if (strategy_rhat_mm.VERSION, strategy_rhat_mm.M_START, strategy_rhat_mm.M_END,
            strategy_rhat_mm.N_TRANCHES, strategy_rhat_mm.POWER, strategy_rhat_mm.QMAX_MW) != (
                "ew5-nel-8-44", 8., 44., 10, 1.5, None,
            ):
        raise ValueError("The loaded MM settings differ from the verified EW5 ladder.")
    return run, strategy, strategy_rhat_mm


def _writer_and_telemetry(raw: dict, rows: list[dict], telemetry: list[dict]) -> dict:
    day = raw["brief"]["delivery_day"]
    round_id = str(raw["release"]["source_round_id"])
    revision = raw["book"]["revision"]
    accepted = [
        row for row in rows
        if row.get("day") == day and str(row.get("round_id") or row.get("round")) == round_id
        and str(row.get("revision")) == str(revision) and not row.get("dry_run")
        and _MARKER in str(row.get("strategy")) and "-jump80-njump40-" in str(row.get("strategy"))
        and not any(word in str(row.get("error", "")) for word in ("resubmitting", "empty book", "kept old"))
    ]
    if not revision or not accepted:
        raise ValueError("Missing writer verification for the accepted EW5 order revision.")
    writer = accepted[-1]
    brief = raw["brief"]
    products = pd.DatetimeIndex(pd.to_datetime(brief["products"], utc=True, format="mixed"))
    opened = recenter._wall_time(brief.get("opened_at"))
    bounds = [
        stamp for value in (raw["book"].get("accepted_at"), brief.get("submission_deadline"), writer.get("utc"))
        if pd.notna(stamp := recenter._wall_time(value))
    ]
    matching = []
    for row in telemetry:
        trace_round = str(row.get("round") or row.get("round_id") or "")
        if (row.get("day") != day or not row.get("aligned") or row.get("strategy") != writer["strategy"]
                or (trace_round and trace_round != round_id)):
            continue
        grid = pd.DatetimeIndex(pd.to_datetime(row.get("products", []), utc=True, format="mixed"))
        if not grid.equals(products):
            continue
        stamp = recenter._wall_time(row.get("utc"))
        # The deployed brief omits the round identifier, so the ladder log
        # can leave it blank. The writer and organizer still match on accepted
        # round and revision. Require a timed, unique full-grid trace for them.
        if not trace_round and (pd.isna(stamp) or not bounds):
            continue
        if pd.notna(stamp) and ((pd.notna(opened) and stamp < opened) or (bounds and stamp > min(bounds))):
            continue
        matching.append(dict(row, linkage="round_id" if trace_round else "accepted_revision_and_timed_product_grid"))
    if not matching:
        raise ValueError("Missing aligned pre-MM inputs matching the accepted round, product grid and submission time.")
    keys = ("d_hat", "s_hat", "n_per_side", "cap_buy", "cap_sell")
    if any(any(row.get(key) != matching[-1].get(key) for key in keys) for row in matching[:-1]):
        raise ValueError("Multiple distinct ladder inputs match the accepted order revision.")
    return matching[-1]


def _quoted(run, mm, product, center, limits) -> list[dict]:
    count = int(limits["max_orders_per_side_per_product"] or 1)
    floor, ceiling = float(limits["price_floor_eur_mwh"]), float(limits["price_cap_eur_mwh"])
    ladder = mm.convex_mm_ladder(center, float(limits["max_buy_mw_per_product"]),
                                 float(limits["max_sell_mw_per_product"]), count, floor, ceiling)
    raw = [{"delivery_utc": product, "side": side, "price_eur_mwh": price, "volume_mw": size}
           for side, price, size in ladder]
    return [order.to_json() for order in run.clip(raw, limits, {product})]


def _precursor(strategy, product, d_hat: float, spread: float, limits: dict) -> float:
    rs = strategy.strategy_v2rs
    n = int(limits["max_orders_per_side_per_product"] or 1)
    side = "buy" if spread > 0 else "sell"
    cap = float(limits[f"max_{side}_mw_per_product"])
    token = rs.v2.ladder_delivery.set(product)
    try:
        with patch.object(rs, "SATURDAY_WEAK_BUY_NO_EXTRA", strategy.SATURDAY_WEAK_BUY_NO_EXTRA):
            tranches = strategy.beta_ladder(
                spread, d_hat, cap, n, limits["price_floor_eur_mwh"], limits["price_cap_eur_mwh"], rs.ladder,
            )
    finally:
        rs.v2.ladder_delivery.reset(token)
    return sum(size if side == "buy" else -size for side, _, size in tranches)


def _switches(lo: float, hi: float, offset: float) -> list[float]:
    """Find the first representable center at each pinned two-decimal price switch."""
    low_cent, high_cent = (round(100 * round(float(x + offset), 2)) for x in (lo, hi))
    points = []
    for cent in range(low_cent + 1, high_cent + 1):
        left, right = lo, hi
        while np.nextafter(left, np.inf) < right:
            mid = left + (right - left) / 2
            if mid in (left, right):
                break
            if round(100 * round(float(mid + offset), 2)) < cent:
                left = mid
            else:
                right = mid
        points.append(right)
    return points


def _alternatives(run, mm, product, native: list[dict], delta: float, limits: dict) -> tuple[list[list[dict]], list[float]]:
    floor, ceiling = float(limits["price_floor_eur_mwh"]), float(limits["price_cap_eur_mwh"])
    n = min(mm.N_TRANCHES, int(limits["max_orders_per_side_per_product"] or 1))
    grid = np.linspace(0, 1, n) if n > 1 else np.array([.5])
    offsets = mm.M_START + (mm.M_END - mm.M_START) * grid
    center_votes = []
    for side, descending, sign in (("buy", True, -1), ("sell", False, 1)):
        prices = sorted((float(order["price_eur_mwh"]) for order in native if order["side"] == side),
                        reverse=descending)
        if len(prices) != n or min(prices) <= floor or max(prices) >= ceiling:
            raise ValueError("Night book is not a full two-sided EW5 ladder away from clipping.")
        center_votes.extend(prices - sign * offsets)
    # Each accepted price is rounded to 0.01 EUR. A small binary rounding
    # enclosure also covers separate evaluation of baseline and candidate sums.
    epsilon = 64 * np.spacing(max(1., abs(floor), abs(ceiling)))
    lo, hi = max(center_votes) - .005 - epsilon, min(center_votes) + .005 + epsilon
    if lo > hi or not floor < lo - offsets[-1] < hi + offsets[-1] < ceiling:
        raise ValueError("Accepted prices do not identify an unclipped EW5 center interval.")
    midpoint = lo + (hi - lo) / 2
    if recenter._signature(_quoted(run, mm, product, midpoint, limits)) != recenter._signature(native):
        raise ValueError("Native EW5 price and volume signature fails at the inferred center.")
    if delta == 0:
        return [native], [lo, hi]
    lo_shifted, hi_shifted = lo + delta - epsilon, hi + delta + epsilon
    if not floor < lo_shifted - offsets[-1] < hi_shifted + offsets[-1] < ceiling:
        raise ValueError("The candidate center interval can hit an exchange price bound.")
    points = {lo_shifted, hi_shifted}
    for offset in np.r_[offsets, -offsets]:
        points.update(_switches(lo_shifted, hi_shifted, offset))
    books = {}
    for center in sorted(points):
        book = _quoted(run, mm, product, center, limits)
        books.setdefault(tuple(recenter._signature(book)), book)
    return list(books.values()), [lo, hi]


def _night_books(models, previous: dict, raw: dict, native: tuple, telemetry: dict,
                 candidate_mw_per_z: float) -> tuple[list, list]:
    run, strategy, mm = models
    brief = raw["brief"]
    limits = brief["order_constraints"]
    products = pd.DatetimeIndex(pd.to_datetime(brief["products"], utc=True))
    if not products.equals(pd.DatetimeIndex(pd.to_datetime(telemetry["products"], utc=True))):
        raise ValueError("The pre-MM telemetry has a different product grid.")
    if (limits["max_buy_mw_per_product"], limits["max_sell_mw_per_product"], telemetry["cap_buy"],
            telemetry["cap_sell"]) != (180, 180, 180, 180):
        raise ValueError("Expected a symmetric 180 MW cap in the signed native ladder.")
    if telemetry["n_per_side"] != limits["max_orders_per_side_per_product"]:
        raise ValueError("Order count limit differs between trade telemetry and the brief.")
    prior_wind, today_wind = strategy._wind_rows(previous), strategy._wind_rows(brief)
    if 23 not in prior_wind or 0 not in today_wind:
        raise ValueError("Missing the original preceding 23:00/current 00:00 wind outlook.")
    z = (float(np.mean(np.array(today_wind[0]) - np.array(prior_wind[23]))) - strategy.JUMP_MU) / strategy.JUMP_SD
    k_real = strategy.strategy_v2rs.v2.K_REAL
    # Preserve the production arithmetic order and verify the emitted spread
    # at the four-decimal precision of the trade telemetry.
    s40 = 40. * z * 2 * k_real / strategy.SIZE_BETA
    candidate_spread = candidate_mw_per_z * z * 2 * k_real / strategy.SIZE_BETA
    actions, audit = [[list(book)] for book in native], []
    for h in _NIGHT_HOURS:
        s_logged, d_hat = float(telemetry["s_hat"][h]), float(telemetry["d_hat"][h])
        if not np.isfinite([s_logged, d_hat]).all() or s_logged != round(s40, 4):
            raise ValueError(f"Night Ŝ at {h:02d}:00 does not match the 40 MW/z opening jump.")
        q40 = _precursor(strategy, products[h], d_hat, s40, limits)
        candidate_target = _precursor(strategy, products[h], d_hat, candidate_spread, limits)
        shift = strategy.RHAT_UNIFIED_ALPHA * (candidate_target - q40)
        actions[h], interval = _alternatives(run, mm, products[h], list(native[h]), shift, limits)
        audit.append({"hour": h, "native_q_mw": q40, "candidate_q_mw": candidate_target, "center_shift_eur_mwh": shift,
                      "native_center_interval": interval, "feasible_rounded_books": len(actions[h])})
    return actions, audit


def _plans(days: list, index: pd.DatetimeIndex, label: str) -> tuple[pd.DataFrame, list[str], tuple]:
    options = max(len(hour) for day in days for hour in day)
    slots = max(1, max(len(book) for day in days for hour in day for book in hour))
    plans = np.zeros((len(index), options, slots, 3))
    for i, hour in enumerate(hour for day in days for hour in day):
        for j in range(options):
            for slot, order in enumerate(hour[min(j, len(hour) - 1)]):
                plans[i, j, slot] = (1 if order["side"] == "buy" else -1, order["price_eur_mwh"], order["volume_mw"])
    fields = [f"{label}_{i}" for i in range(options * slots * 3)]
    return pd.DataFrame(plans.reshape(len(index), -1), index=index, columns=fields), fields, plans.shape[1:]


class _Policy:
    DEFAULTS = {"night_jump": False}

    def __init__(self, native: tuple, candidate: tuple, candidate_mw_per_z: float):
        self.name = f"grid_prod_ew5_night_40_to_{candidate_mw_per_z:g}"
        self._books = {False: native, True: candidate}

    def fit_predict(self, split, params):
        fields, shape = self._books[params["night_jump"]]
        return split.test_df[fields].to_numpy(dtype=float).reshape(-1, *shape)


class _Replay(_ActualBookReplay):
    def __init__(self, *args, book_fields: list[str], upper: bool):
        super().__init__(*args)
        self._book_fields = book_fields
        self._upper = upper

    def load_split(self, zone):
        return replace(super().load_split(zone), feature_cols=self._book_fields)

    def score(self, split, predictions):
        chosen = predictions[:, 0].copy()
        if predictions.shape[1] > 1:
            for i, product in enumerate(split.test_df.index):
                day, hour = product.normalize(), product.hour
                if hour not in _NIGHT_HOURS:
                    continue
                replay = self._replays[day]
                scored = []
                for plan in predictions[i]:
                    book = [{"delivery_utc": product,
                             "side": "buy" if side == 1 else "sell", "price_eur_mwh": float(price),
                             "volume_mw": float(size)} for side, price, size in plan if size > 0]
                    if recenter._signature(book) == recenter._signature(replay.old_orders[hour]):
                        scored.append(replay.actual_pnl[hour])
                        continue
                    cp, q = reclear_hour(replay.curves[hour], replay.old_orders[hour], book)
                    if np.isclose(cp, replay.da[hour], atol=.00005 + 1e-9, rtol=0):
                        cp = replay.da[hour]
                    rt = replay.settlement[hour] - self._settlement_impact * (q - replay.actual_mwh[hour])
                    pnl = 0.0 if q == 0 else q * (rt - cp)
                    if not np.isfinite(pnl):
                        raise ValueError(f"Nonfinite bound on {product}.")
                    scored.append(pnl)
                chosen[i] = predictions[i, np.argmax(scored) if self._upper else np.argmin(scored)]
        return super().score(split, chosen)


def evaluate(args) -> dict:
    models = _verified_source(args.repo)
    first, stop = pd.to_datetime([args.start, args.stop], utc=True)
    if first >= stop or any(value != value.normalize() for value in (first, stop)):
        raise ValueError("Use an ordered interval of UTC delivery dates.")
    break_at = None if args.break_at is None else pd.Timestamp(args.break_at, tz="UTC")
    if break_at is not None and (not first < break_at < stop or break_at != break_at.normalize()):
        raise ValueError("The optional break must be a delivery date inside the replay interval.")
    args.outdir.mkdir(parents=True, exist_ok=True)
    writer, telemetry = _read_rows(args.writer_log), _read_rows(args.shat)
    frame = pd.read_parquet(args.panel, columns=[*trading._FEATURES[:-1], "da", "settlement", "team_mwh"])
    grid = pd.date_range(first, stop, inclusive="left", freq="h", unit=frame.index.unit)
    if not grid.isin(frame.index).all():
        raise ValueError("The panel does not cover every requested delivery hour.")
    test, replays, receipts = trading._prepare_cached(frame.loc[grid], args.official, args.feeds, args.outdir)
    paired, native, proposed, audit = {}, [], [], []
    for (day, _), receipt in zip(test.groupby(test.index.normalize(), sort=False), receipts, strict=True):
        day_id = str(day.date())
        record = {"day": day_id, "receipt_status": receipt["status"], "reason": None}
        try:
            if day not in replays:
                raise ValueError(receipt["reason"] or "The native receipts did not validate.")
            replay = replays[day]
            raw = trading._read(args.official / f"{day_id}.json.gz")
            previous = trading._read(args.official / f"{(day - pd.Timedelta(days=1)).date()}.json.gz")
            columns = _writer_and_telemetry(raw, writer, telemetry)
            actions, products = _night_books(models, previous["brief"], raw, replay.old_orders, columns, args.candidate_mw_per_z)
            record.update(round_id=raw["release"]["source_round_id"], revision=raw["book"]["revision"], hours=products,
                          telemetry_linkage=columns["linkage"], telemetry_written_at=columns.get("utc"))
            paired[day] = replay
            native.append([[list(book)] for book in replay.old_orders])
            proposed.append(actions)
        except (IndexError, KeyError, TypeError, ValueError, OSError) as exc:
            record["reason"] = str(exc)
        audit.append(record)
    _write_json(args.outdir / "prod_night_live_audit.json", {"days": audit})
    if not paired:
        raise ValueError("No requested dates passed both receipt and EW5 reconstruction checks.")

    test = test.loc[test.index.normalize().isin(paired)]
    old, old_fields, old_shape = _plans(native, test.index, "native")
    new, new_fields, new_shape = _plans(proposed, test.index, "candidate")
    test = test.join(old).join(new)
    train = test.iloc[:0]
    phase = f"ew5_night_live_{first:%Y%m%d}_{stop:%Y%m%d}"
    periods = [str(day.date()) for day in paired]
    options = {"zone": "dev", "runs_dir": args.runs, "check_causality": True}
    receipt, _ = run_evaluation(trading._TradingProblem(train, test, paired, phase, 0., True, {}, True),
                                trading._ReceiptReference(), note="grid-ew5-night-live:receipts", **options)
    _paired(receipt, periods, args.runs)
    policy = _Policy((old_fields, old_shape), (new_fields, new_shape), args.candidate_mw_per_z)
    scenarios = {}
    for impact in trading._SCENARIOS:
        field_args = (train, test, paired, phase, impact, False, {}, False)
        lower = _Replay(*field_args, book_fields=old_fields + new_fields, upper=False)
        upper = _Replay(*field_args, book_fields=old_fields + new_fields, upper=True)
        control, _ = run_evaluation(lower, policy, baseline_run_id=receipt.run_id,
                                    note=f"grid-ew5-night-live:native:K={impact:g}", **options)
        _paired(control, periods, args.runs)
        if (control.period_scores != receipt.period_scores or not control.gate["identical"]
                or control.extra_metrics["changed_book_hours"] != 0):
            raise ValueError("The as-played control fails exact receipt parity.")
        scenario = {"native": _pnl_evidence(control, receipt)}
        for label, problem in (("lower", lower), ("upper", upper)):
            result, _ = run_evaluation(problem, policy, params={"night_jump": True}, baseline_run_id=control.run_id,
                                       note=f"grid-ew5-night-live:{args.candidate_mw_per_z:g}-cent-{label}:K={impact:g}", **options)
            _paired(result, periods, args.runs)
            evidence = _pnl_evidence(result, control)
            gains = pd.Series(evidence["daily_delta_eur"])
            if break_at is not None:
                days = pd.to_datetime(gains.index, utc=True)
                evidence["by_window"] = {"initial": _window_stats(gains[days < break_at]),
                                         "latest": _window_stats(gains[days >= break_at])}
            scenario[label] = evidence
        scenarios[str(impact)] = scenario
    report = {
        "pin": PIN, "candidate_mw_per_z": args.candidate_mw_per_z, "coverage": {"paired_dates": periods, "requested_days": (stop - first).days},
        "cent_bounds": "Per-product minimum and maximum after re-clearing every conservatively feasible rounded book. "
                       "These are outcome sensitivity bounds, rather than executable order-selection policies.",
        "sources": {name: _digest(path) for name, path in (
            ("panel_sha256", args.panel), ("official_manifest_sha256", args.official / "manifest.json"),
            ("writer_log_sha256", args.writer_log), ("shat_sha256", args.shat),
        )},
        "actual_receipts": _pnl_evidence(receipt), "scenarios": scenarios,
    }
    _write_json(args.outdir / "prod_night_live.json", report)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("panel", "official", "feeds", "shat", "writer-log", "runs", "outdir"):
        parser.add_argument(f"--{option}", required=True, type=Path)
    parser.add_argument("--repo", type=Path, default=Path("."))
    parser.add_argument("--start", required=True)
    parser.add_argument("--stop", required=True, help="Exclusive UTC delivery date.")
    parser.add_argument("--break-at")
    parser.add_argument("--candidate-mw-per-z", type=int, choices=(50, 60), default=60)
    args = parser.parse_args()
    report = evaluate(args)
    print(json.dumps({"coverage": report["coverage"], "pin": report["pin"]}))


if __name__ == "__main__":
    main()
