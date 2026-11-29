"""Extend the frozen clean panel and replay the current selector on new openings."""

from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd

from research.grid_model import current_r3, extension_capture, panel
from research.grid_model.study import _read_json, _with_predictions
from sf_harness.strategies.grid_fit import TARGET_HATS


FIRST = date(2027, 3, 14)
SELECTOR_COMMIT = "e2fc631e4830f006499bd4fee56951d7cfa1347f"
PANEL_NAME = "forward_panel.parquet"


def _merge(prefix: Path, fresh: Path, inputs: Path, stop: date) -> tuple[Path, Path]:
    start = date.fromisoformat(panel.START)
    if stop <= FIRST:
        raise ValueError(f"The exclusive stop must be after {FIRST}.")
    if inputs.resolve() in (prefix.resolve(), fresh.resolve()):
        raise ValueError("The joined inputs need a separate destination.")
    old = extension_capture._manifest(prefix / "official" / "manifest.json", start, FIRST)
    new = extension_capture.verify_capture(fresh, first=FIRST, last=stop)
    if old["team"] != new["team"]:
        raise ValueError("The frozen panel and the new capture belong to different teams.")
    # This prefix ends on the organizer's three-day boundary. Reuse the original
    # linker and restore its historical defaults before loading the new panel.
    with patch.multiple(extension_capture, START=FIRST, STOP=stop):
        return extension_capture.merge_inputs(prefix / "official", prefix / "feeds", fresh, inputs)


def prepare(prefix: Path, fresh: Path, inputs: Path, previous_panel: Path, frozen: Path, outdir: Path,
            *, stop: date) -> tuple[Path, Path, Path]:
    """Join verified inputs and write the clean forecasts after checking prefix parity."""
    fields = list(TARGET_HATS.values())
    previous = pd.read_parquet(previous_panel, columns=fields)
    expected = pd.date_range(date.fromisoformat(panel.START), FIRST, inclusive="left", freq="h",
                             tz="UTC", unit=previous.index.unit)
    if not previous.index.equals(expected):
        raise ValueError(f"Expected the full frozen hourly panel ending before {FIRST} in {previous_panel}.")

    official, feeds = _merge(prefix, fresh, inputs, stop)
    raw = extension_capture.load_panel(official, feeds, stop=stop)
    raw.index = raw.index.as_unit(previous.index.unit)
    clean = _with_predictions(raw, _read_json(frozen)["groups"])
    np.testing.assert_allclose(clean.loc[expected, fields], previous, rtol=1e-10, atol=1e-7, equal_nan=True,
                               err_msg="Frozen 591-day clean forecast prefix")
    outdir.mkdir(parents=True, exist_ok=True)
    panel_path = outdir / PANEL_NAME
    pending = panel_path.with_suffix(".parquet.part")
    clean.to_parquet(pending)
    pending.replace(panel_path)
    print(f"Wrote clean hourly panel through {stop} exclusive after checking the frozen prefix.", flush=True)
    return panel_path, official, feeds


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("prefix", "fresh", "inputs", "previous-panel", "frozen", "archive", "outdir"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--repo", type=Path, default=Path("."))
    parser.add_argument("--stop", type=date.fromisoformat, required=True, help="Exclusive UTC delivery date.")
    args = parser.parse_args()
    panel_path, official, feeds = prepare(
        args.prefix, args.fresh, args.inputs, args.previous_panel, args.frozen, args.outdir, stop=args.stop,
    )
    current_r3.capture(panel_path, official, feeds, args.archive, args.repo, args.outdir,
                       selector_commit=SELECTOR_COMMIT)


if __name__ == "__main__":
    main()
