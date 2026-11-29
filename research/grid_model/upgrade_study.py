"""Screen physical upgrades, freeze their choices, and replay the registered 180 MW window."""

import argparse
from datetime import date
import gzip
import json
from pathlib import Path

import numpy as np
import pandas as pd

from research.grid_model import extension_capture, transfer, upgrade_demand, upgrade_thermal
from research.grid_model.study import _with_predictions, _write_json
from sf_harness.strategies.grid_fit import TARGET_HATS


FRESH_START = "2026-12-13"
STOP = "2027-03-14"


def _check_prefix(rebuilt, previous, columns):
    prior = pd.read_parquet(previous, columns=list(columns))
    if not rebuilt.index[: len(prior)].as_unit("ns").equals(prior.index.as_unit("ns")):
        raise ValueError(f"Different UTC product grid from {previous.name}")
    np.testing.assert_allclose(rebuilt.loc[prior.index, columns], prior, rtol=1e-10, atol=1e-7, equal_nan=True,
                               err_msg=f"Frozen 500-day prefix of {previous.name}")


def prepare(args):
    """Rebuild the original 500 days before scoring newly captured days."""
    from research.grid_model.upgrade_inputs import merge

    official, feeds = merge(args.prefix, args.fresh, args.inputs, stop=date.fromisoformat(STOP))
    raw = extension_capture.load_panel(official, feeds, stop=date.fromisoformat(STOP))
    raw.index = raw.index.as_unit(pd.read_parquet(args.previous / "clean_predictions.parquet", columns=[]).index.unit)
    frozen = json.loads(args.frozen.read_text())
    clean = _with_predictions(raw, frozen["groups"])
    _check_prefix(clean, args.previous / "clean_predictions.parquet", list(TARGET_HATS.values()))
    clean = upgrade_demand.add_inputs(clean, feeds)
    clean.to_parquet(args.out / "upgrade_panel.parquet")
    print(f"Gate-censored clean forecast panel ready: {len(clean) // 24} days", flush=True)


def replay(args):
    from research.grid_model.upgrade_execution import structural_tape

    raw = pd.read_parquet(args.out / "upgrade_panel.parquet", columns=["da", "settlement", "gate_utc"])
    official, feeds = args.inputs / "official", args.inputs / "feeds"
    result, orders, provenance = transfer._production_forecasts(raw, official, feeds, args.archive, args.pinned_repo,
                                                               extra_components=structural_tape)
    _check_prefix(result, args.previous / "absolute_production_forecasts.parquet",
                  [*transfer._STRUCTURAL_OUTPUTS.values(), "da", "spread_hat", "settlement", "ladder_cap_mw"])
    prefix_books = [book for book in orders if book["day"] < FRESH_START]
    with gzip.open(args.previous / "pinned_orders.jsonl.gz", "rt") as src:
        for old, new in zip(src, prefix_books, strict=True):
            if json.loads(old) != json.loads(json.dumps(new, default=str)):
                raise ValueError(f"Pinned order tape changed on {new['day']}")
    result.to_parquet(args.out / "upgrade_production.parquet")
    with gzip.open(args.out / "pinned_orders.jsonl.gz", "wt", compresslevel=1) as stream:
        for book in orders:
            stream.write(json.dumps(book, default=str, allow_nan=False) + "\n")
    _write_json(args.out / "upgrade_provenance.json", provenance)


def score(args):
    from research.grid_model.upgrade_components import qualify_substitutions, run_auction, run_components
    from research.grid_model.upgrade_execution import evaluate_upgrades

    clean = pd.read_parquet(args.out / "upgrade_panel.parquet")
    producer = pd.read_parquet(args.out / "upgrade_production.parquet")
    if not clean.index.equals(producer.index):
        raise ValueError("Production replay and clean forecast timestamps differ")
    frame = clean.assign(production_thermal_mw=producer.thermal_available_mw, production_demand_mw=producer.demand_mw,
                         production_da=producer.da)
    r3 = frame.loc[frame.index >= "2026-11-23", ["buy_cap", "sell_cap"]]
    if not r3.eq(180).all().all():
        raise ValueError("Opening limits differ from the registered 180 MW phase")
    r2 = run_components(frame.loc[frame.index < "2026-11-23"], args.out, args.runs, "r2")
    dev = run_components(frame.loc[frame.index < FRESH_START], args.out, args.runs, "dev")
    slots = qualify_substitutions(dev, r2)
    _write_json(args.out / "upgrade_choices.json", {"pinned": transfer.PINNED_ORIGIN, "slots": slots,
                "auction": "clean DA", "execution": "pinned native spread, sizing, and limits",
                "decision_data_stop_exclusive": FRESH_START})
    print(f"Development substitutions frozen: {slots}", flush=True)
    for phase in ("fresh", "r3_latest", "r3_all"):
        run_components(frame, args.out, args.runs, phase)
    run_auction(frame, args.out, args.runs)
    thermal = pd.Series(upgrade_thermal.forecast(frame), index=frame.index) if slots["thermal_available_mw"] else None
    demand = pd.Series(upgrade_demand.forecast(frame), index=frame.index) if slots["demand_mw"] else None
    evaluate_upgrades(clean, producer, thermal, demand, pinned_orders=args.out / "pinned_orders.jsonl.gz",
                      official=args.inputs / "official", feeds=args.inputs / "feeds", runs_dir=args.runs,
                      outdir=args.out, start=FRESH_START, stop=STOP, break_at="2027-02-24")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("prepare", "replay", "score"))
    for name in ("out", "inputs", "prefix", "fresh", "previous", "frozen", "archive", "pinned-repo", "runs"):
        parser.add_argument("--" + name, type=Path, required=name in {"out", "inputs"})
    args = parser.parse_args()
    required = {"prepare": ("previous", "prefix", "fresh", "frozen"), "replay": ("previous", "archive", "pinned_repo"),
                "score": ("runs",)}
    missing = [name for name in required[args.stage] if getattr(args, name) is None]
    if missing:
        parser.error(f"{args.stage} requires " + ", ".join("--" + name.replace("_", "-") for name in missing))
    args.out.mkdir(exist_ok=True, parents=True)
    {"prepare": prepare, "replay": replay, "score": score}[args.stage](args)


if __name__ == "__main__":
    main()
