"""Offline harness dev experiment on the quantity of the book actually submitted."""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from research.grid_model import trading
from research.grid_model.execution import _VOLUME_TICKS
from research.grid_model.panel import _released_day
from research.grid_model.price_sizing import _MIN_ORDER, _SizingReplay
from research.grid_model.spread_veto import _actual_actions, _actual_orders
from research.grid_model.upgrade_execution import _paired
from sf_harness.evaluator import run_evaluation
from sf_harness.store import load_summary, read_ledger


DAY = pd.Timedelta(days=1)
PRIMARY_K = 0.02


class SizePolicy:
    name = "order_size_response"
    DEFAULTS = {"resize": False, "factor": 1.0, "trailing_marginal": False}

    def __init__(self, fields):
        self.fields = fields

    def fit_predict(self, split, params):
        gate = split.test_df
        plan = gate[self.fields].to_numpy(dtype=float, copy=True).reshape(len(gate), -1, 3)
        if params["trailing_marginal"]:
            # Labels are scored outcomes. Each gate can see only fully matured prior days.
            history = gate["full_minus_half"].iloc[::24].rolling(28, min_periods=28).mean()
            cutoff = pd.DatetimeIndex(gate["gate_utc"]).normalize() - DAY
            cutoff = pd.DatetimeIndex(np.minimum(cutoff, gate.index.normalize() - 2 * DAY))
            factor = np.where(history.reindex(cutoff).to_numpy() < 0, 0.5, 1.0)
        elif params["resize"]:
            factor = np.full(len(gate), params["factor"])
        else:
            return plan
        for side, cap in ((1, "buy_cap"), (-1, "sell_cap")):
            selected = plan[:, :, 0] == side
            volume = np.where(selected, plan[:, :, 2], 0.0)
            total = volume.sum(axis=1)
            headroom = np.divide(gate[cap].to_numpy(), total, out=np.ones(len(gate)), where=total > 0)
            scale = np.minimum(factor, headroom)
            changed = selected & (np.abs(scale - 1) > 1e-12)[:, None]
            lots = np.floor(volume * scale[:, None] * _VOLUME_TICKS + 1e-8) / _VOLUME_TICKS
            plan[:, :, 2] = np.where(changed, np.where(lots >= gate[_MIN_ORDER].to_numpy()[:, None], lots, 0), plan[:, :, 2])
        return plan


class SizeReplay(_SizingReplay):
    def score(self, split, predictions):
        result = super().score(split, predictions)
        admitted = split.test_df.index.normalize().isin(self._replays)
        days = len(result.period_ids)
        result.extra_metrics["offered_mwh_day"] = float(predictions[admitted, :, 2].sum() / days)
        result.extra_metrics["absolute_net_mwh_day"] = float(np.abs(result.hourly_results["filled_mwh"]).sum() / days)
        return result


def evaluate(args):
    cap = args.cap
    start, stop = (("2025-07-31", "2026-11-23") if cap == 60 else ("2026-11-23", "2027-07-29"))
    first, end = pd.to_datetime([start, stop], utc=True)
    frame = pd.read_parquet(args.panel, columns=[*trading._FEATURES[:-1], "da", "settlement", "team_mwh"])
    hours = pd.date_range(first, end, inclusive="left", freq="h", unit=frame.index.unit)
    rows = frame.loc[hours]
    if not rows[["buy_cap", "sell_cap"]].eq(cap).all().all():
        raise ValueError("Unexpected capacity on the targeted phase")
    test, replays, audit = trading._prepare(rows, args.official, args.feeds, {})
    source = {}
    test[_MIN_ORDER] = 1 / _VOLUME_TICKS
    for day, replay in replays.items():
        daily = test.loc[day:day + DAY - pd.Timedelta(seconds=1)]
        stamp = day.date().isoformat()
        raw = trading._read(args.official / f"{stamp}.json.gz")
        curve_file = trading._read(args.feeds / f"{stamp}-curves.json.gz")
        if raw["release"]["source_round_id"] != _released_day(curve_file["days"], day)["source_round_id"]:
            raise ValueError(f"Released curves are from a different round on {stamp}")
        _, source[stamp] = _actual_orders(daily, replay, args.official)
        test.loc[daily.index, _MIN_ORDER] = raw["brief"]["order_constraints"].get("min_order_volume_mw", 1 / _VOLUME_TICKS)
    actions, fields = _actual_actions(test.loc[test.index.normalize().isin(replays)], source)
    test = test.join(actions.reindex(test.index, fill_value=0))
    test["full_minus_half"] = np.nan
    train = test.iloc[:0].copy()
    policy, cache = SizePolicy(fields), {}
    phase = f"order_size_response_{cap}_{start}_{stop}"
    options = dict(zone="dev", runs_dir=args.runs, check_causality=True)
    periods = list(source)
    print(f"{cap} MW: {len(periods)} of {len(audit)} dates reproduced", flush=True)
    receipt, _ = run_evaluation(trading._TradingProblem(train, test, replays, phase, 0, True, {}, True),
                                trading._ReceiptReference(), note="order-size-response:receipts", **options)
    _paired(receipt, periods, args.runs)
    output = {"receipt": receipt.run_id, "excluded": [r for r in audit if r["status"] != "paired"], "scenarios": {}}
    for k in (PRIMARY_K, 0., 0.0087, 0.028):
        scorer = SizeReplay(train, test, replays, phase, k, False, cache, False,
                            fields=fields, windows={"phase": (first, end)})
        def measure(params, baseline):
            run, _ = run_evaluation(scorer, policy, params=params, baseline_run_id=baseline.run_id,
                                    note=f"order-size-response:{cap}:K={k}:{params}", **options)
            _paired(run, periods, args.runs)
            return run
        native = measure({}, receipt)
        if not native.gate["identical"] or native.period_scores != receipt.period_scores:
            raise ValueError("Native book failed exact parity")
        ids = {"1": native.run_id}
        for factor in (0.25, 0.5, 0.75, 2.0):
            result = measure({"resize": True, "factor": factor}, native)
            ids[str(factor)] = result.run_id
            if k == PRIMARY_K and factor == 0.5:
                delta = pd.Series(np.subtract(native.period_scores, result.period_scores), index=pd.to_datetime(periods, utc=True))
                test["full_minus_half"] = delta.reindex(test.index.normalize()).to_numpy()
        adaptive = measure({"trailing_marginal": True}, native)
        ids["adaptive"] = adaptive.run_id
        output["scenarios"][str(k)] = ids
        print(k, ids, flush=True)
    # Resolve every ID against the ledger and its persisted summary before reporting.
    ledger = {r.get("run_id") for r in read_ledger(args.runs, limit=None)}
    for ids in output["scenarios"].values():
        for run_id in ids.values():
            if run_id not in ledger or load_summary(run_id, args.runs)["n_periods"] != len(periods):
                raise ValueError(f"Unverified run {run_id}")
    trading._write_json(args.output, output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("panel", "official", "feeds", "runs", "output"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--cap", type=int, choices=[60, 180], required=True)
    evaluate(parser.parse_args())
