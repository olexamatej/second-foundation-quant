"""Replay a fixed size cut using timestamp-verified D−2 settlements."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import json
from pathlib import Path
import subprocess

import numpy as np
import pandas as pd

from research.grid_model import extension_capture, panel, trading
from research.grid_model.price_sizing import _MIN_ORDER
from research.grid_model.spread_veto import _actual_actions, _actual_orders, _evidence
from research.grid_model.study import _write_json
from research.grid_model.upgrade_execution import _paired, _window_stats
from research.order_size_response.replay import SizePolicy, SizeReplay
from sf_harness.evaluator import run_evaluation

START = pd.Timestamp("2026-11-23", tz="UTC")
STOP = pd.Timestamp("2027-10-18", tz="UTC")
DAY = pd.Timedelta(days=1)
LOSS_THRESHOLD = -34951.016939045505
TRIGGER = "verified_d2_loss"


def sources(root, days):
    captures = sorted(root.glob("grid-*/official"))
    official, feeds = {}, {}
    for day in days:
        name = str(day.date())
        for directory in captures:
            original = directory / f"{name}.json.gz"
            curves = directory.parent / "feeds" / f"{name}-curves.json.gz"
            if original.is_file() and curves.is_file():
                official[day], feeds[day] = original, curves
                break
        else:
            raise FileNotFoundError(f"No matched official archive and curves for {name}")
    return official, feeds


def archived_pnl(original):
    receipts = original["receipts"]
    if original.get("unsubmitted") and not receipts:
        return 0.0
    score = original["book"]["score"]
    if (not original["release"]["complete"] or not score["pnl_complete"] or not receipts
            or not all(row["pnl_available"] for row in receipts)):
        raise ValueError("Expected complete official PnL for the submitted book")
    pnl = sum(row["pnl_eur"] for row in receipts)
    if abs(pnl - score["pnl_eur"]) >= 0.005:
        raise ValueError("Hourly and daily receipts disagree")
    return pnl


def get_round(base_url, original):
    round_id = original["release"]["source_round_id"]
    response = subprocess.run(
        ["curl", "--fail", "--silent", "--show-error", "--max-time", "8",
         f"{base_url.rstrip('/')}/api/agent/v1/rounds/{round_id}"],
        check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    recorded = json.loads(response.stdout)
    if recorded["round_id"] != round_id or recorded["game_id"] != original["game"]:
        raise ValueError("Index record conflicts with the original round")
    return recorded


def verify_trigger(base_url, prior, target):
    observed_loss = archived_pnl(prior)
    evidence = {"source_day": prior["brief"]["delivery_day"], "official_pnl_eur": observed_loss}
    if observed_loss > LOSS_THRESHOLD:
        return {**evidence, "status": "above_threshold"}
    delivery_end = pd.Timestamp(prior["market"][-1]["delivery_end"])
    simulated_gate = pd.Timestamp(target["brief"]["simulated_gate_at"])
    if delivery_end > simulated_gate:
        return {**evidence, "status": "delivery_incomplete"}
    try:
        earlier = get_round(base_url, prior)
        later = get_round(base_url, target)
    except subprocess.CalledProcessError as error:
        return {**evidence, "status": "unavailable", "error": error.stderr.strip()}
    release = earlier.get("release") or {}
    brief = later.get("brief") or {}
    release_seen = release.get("first_seen_utc")
    opening_seen = brief.get("first_seen_utc")
    evidence.update(release_seen_utc=release_seen, opening_seen_utc=opening_seen,
                    release_round_id=earlier["round_id"], opening_round_id=later["round_id"],
                    published_team_hours=release.get("published_team_hours"),
                    published_team_pnl_eur=release.get("published_team_pnl_eur"))
    published_pnl = evidence["published_team_pnl_eur"]
    if (not release_seen or not opening_seen or not brief.get("gate_utc")
            or pd.Timestamp(brief["gate_utc"]) != simulated_gate or not earlier.get("current_release")
            or release.get("voided_by") or not release.get("complete")
            or (evidence["published_team_hours"] or 0) < len(prior["receipts"])
            or published_pnl is None or abs(published_pnl - observed_loss) >= 0.005):
        return {**evidence, "status": "unverified_release"}
    if pd.Timestamp(release_seen) >= pd.Timestamp(opening_seen):
        return {**evidence, "status": "seen_after_opening"}
    return {**evidence, "status": "verified" if published_pnl <= LOSS_THRESHOLD else "above_threshold"}


def audit(base_url, raw, days):
    entries = {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        tasks = {day: pool.submit(verify_trigger, base_url, raw[day - 2 * DAY], raw[day])
                 for day in days if day - 2 * DAY in raw}
        for day in days:
            key = str(day.date())
            entries[key] = tasks[day].result() if day in tasks else {"status": "phase_warmup"}
    return entries


class PostLossSize(SizePolicy):
    name = "post_loss_d2_size_75"
    DEFAULTS = {"post_loss_resize": False}

    def fit_predict(self, split, params):
        original = super().fit_predict(split, SizePolicy.DEFAULTS)
        if not params["post_loss_resize"]:
            return original
        smaller = super().fit_predict(split, {**SizePolicy.DEFAULTS, "resize": True, "factor": 0.75})
        return np.where(split.test_df[TRIGGER].to_numpy()[:, None, None], smaller, original)


class PostLossReplay(SizeReplay):
    def load_split(self, zone):
        split = super().load_split(zone)
        return replace(split, feature_cols=[*split.feature_cols, TRIGGER])


def evaluate(root, output, base_url, audit_only=False, conditional_timing=False):
    days = pd.date_range(START, STOP, freq="D", inclusive="left")
    official_paths, curve_paths = sources(root, days)
    raw = {day: panel._read(path) for day, path in official_paths.items()}
    output.mkdir(parents=True, exist_ok=True)
    timing_path = output / "timing.json"
    timing = json.loads(timing_path.read_text()) if timing_path.is_file() else audit(base_url, raw, days)
    _write_json(timing_path, timing)
    if audit_only:
        return
    triggers = {day for day, item in timing.items() if item["status"] == "verified"}
    print(f"Timing verified before opening for {len(triggers)} potential trigger dates", flush=True)
    if conditional_timing:
        triggers.update(
            day for day, item in timing.items() if item["status"] == "seen_after_opening"
            and pd.Timestamp(item["release_seen_utc"]) - pd.Timestamp(item["opening_seen_utc"]) <= pd.Timedelta(seconds=1)
            and item["published_team_pnl_eur"] <= LOSS_THRESHOLD
        )
    print(f"Scoring {len(triggers)} trigger dates, conditional_timing={conditional_timing}", flush=True)
    if not triggers:
        _write_json(output / "results.json", {"strict_triggers": 0, "decision": "HOLD"})
        return
    official, feeds = output / "official", output / "feeds"
    for directory in (official, feeds):
        directory.mkdir(exist_ok=True)
    for path, directory in [(file, official) for file in official_paths.values()] + [
            (file, feeds) for file in curve_paths.values()]:
        link = directory / path.name
        if not link.exists():
            link.symlink_to(path.resolve())
    frames = []
    for day in days:
        frame, _ = panel._opening_and_settlement(
            extension_capture._book_without_missing_empty_score(raw[day]), day, panel._products(day))
        frames.append(frame)
    frame = pd.concat(frames).assign(da_hat=0.0, settlement_hat=0.0)
    test, replays, parity = trading._prepare(frame, official, feeds, {})
    test[TRIGGER] = test.index.normalize().strftime("%Y-%m-%d").isin(triggers)
    test[_MIN_ORDER] = 0.001
    orders = {}
    for day, replay in replays.items():
        daily = test.loc[day:day + DAY - pd.Timedelta(seconds=1)]
        name = str(day.date())
        curve_release = panel._released_day(panel._read(curve_paths[day])["days"], day)
        if raw[day]["release"]["source_round_id"] != curve_release["source_round_id"]:
            raise ValueError(f"Release mismatch on {name}")
        _, orders[name] = _actual_orders(daily, replay, official)
        test.loc[daily.index, _MIN_ORDER] = raw[day]["brief"]["order_constraints"].get("min_order_volume_mw", 0.001)
    actions, fields = _actual_actions(test.loc[test.index.normalize().isin(replays)], orders)
    test = test.join(actions.reindex(test.index, fill_value=0))
    train = test.iloc[:0].copy()
    policy = PostLossSize(fields)
    phase = "post_loss_size_180_conditional" if conditional_timing else "post_loss_size_180"
    options = dict(zone="dev", runs_dir=output / "runs", check_causality=True)
    receipt, _ = run_evaluation(trading._TradingProblem(train, test, replays, phase, 0, True, {}, True),
                                trading._ReceiptReference(), note="post-loss-d2-size-75:receipts", **options)
    periods = list(orders)
    _paired(receipt, periods, options["runs_dir"])
    report = {"conditional_timing": conditional_timing, "receipt": receipt.run_id, "excluded": [row for row in parity if row["status"] != "paired"],
              "unpaired_triggers": sorted(triggers - set(periods)), "scenarios": {}}
    cache = {}
    for k in (0.02, 0.0087, 0.028):
        scorer = PostLossReplay(train, test, replays, phase, k, False, cache, False,
                                fields=fields, windows={"phase": (START, STOP)})
        native, _ = run_evaluation(scorer, policy, baseline_run_id=receipt.run_id,
                                   note=f"post-loss-d2-size-75:off:K={k}", **options)
        _paired(native, periods, options["runs_dir"])
        if not native.gate["identical"] or native.period_scores != receipt.period_scores:
            raise ValueError("Flag-off replay did not reproduce official receipts")
        resized, _ = run_evaluation(scorer, policy, params={"post_loss_resize": True},
                                     baseline_run_id=native.run_id, note=f"post-loss-d2-size-75:on:K={k}", **options)
        _paired(resized, periods, options["runs_dir"])
        gain = pd.Series(np.subtract(resized.period_scores, native.period_scores), index=periods)
        if gain.loc[~gain.index.isin(triggers)].ne(0).any():
            raise ValueError("Orders changed outside verified trigger days")
        triggered = gain.loc[gain.index.isin(triggers)]
        report["scenarios"][str(k)] = {"native": _evidence(native, native), "resized": _evidence(resized, native),
                                       "trigger_days": _window_stats(triggered),
                                       "trigger_days_ex_top5": _window_stats(triggered.sort_values().iloc[:-5])}
    _write_json(output / "results.json", report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("data/market_index"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--base-url", default="https://sf.krejzac.cz")
    parser.add_argument("--audit-only", action="store_true")
    parser.add_argument("--conditional-timing", action="store_true")
    args = parser.parse_args()
    evaluate(args.root, args.output, args.base_url, args.audit_only, args.conditional_timing)
