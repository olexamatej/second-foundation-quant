"""Append newly released Round 3 days to the frozen clean forecast panel."""

import argparse
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from research.grid_model import extension_capture, panel, upgrade_inputs
from research.grid_model.study import _read_json, _with_predictions
from sf_harness.strategies.grid_fit import TARGET_HATS


FRESH_START = date(2027, 5, 22)
PREFIX_STOP = date(2027, 5, 23)
PANEL_NAME = "all_r3_panel.parquet"


def prepare(prefix: Path, fresh: Path, inputs: Path, previous_panel: Path, frozen: Path, outdir: Path,
            *, stop: date, prefix_stop: date = PREFIX_STOP) -> tuple[Path, Path, Path]:
    """Verify the overlapping capture and write the extended, parity-checked panel."""
    if stop <= prefix_stop:
        raise ValueError(f"The exclusive stop must be after the frozen prefix ending before {prefix_stop}.")
    panel_path = outdir / PANEL_NAME
    if panel_path.resolve() == previous_panel.resolve():
        raise ValueError("The extended panel needs a separate destination.")

    fields = list(TARGET_HATS.values())
    previous = pd.read_parquet(previous_panel, columns=fields)
    expected = pd.date_range(date.fromisoformat(panel.START), prefix_stop, inclusive="left",
                             freq="h", tz="UTC", unit=previous.index.unit)
    if not previous.index.equals(expected):
        raise ValueError(f"Expected the full frozen hourly panel ending before {prefix_stop} in {previous_panel}.")
    frozen_groups = _read_json(frozen)["groups"]

    official, feeds = upgrade_inputs.merge(prefix, fresh, inputs, stop=stop, prefix_stop=prefix_stop)
    raw = extension_capture.load_panel(official, feeds, stop=stop)
    raw.index = raw.index.as_unit(previous.index.unit)
    clean = _with_predictions(raw, frozen_groups)
    np.testing.assert_allclose(clean.loc[expected, fields], previous, rtol=1e-10, atol=1e-7, equal_nan=True,
                               err_msg=f"Frozen clean forecast prefix ending before {prefix_stop}")
    clean.loc[expected, fields] = previous.to_numpy()

    outdir.mkdir(parents=True, exist_ok=True)
    pending = panel_path.with_suffix(".parquet.part")
    clean.to_parquet(pending)
    pending.replace(panel_path)
    print(f"Wrote {panel_path} through {stop} exclusive after checking the frozen prefix.", flush=True)
    return panel_path, official, feeds


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("prefix", "fresh", "inputs", "previous-panel", "frozen", "outdir"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--prefix-stop", type=date.fromisoformat, default=PREFIX_STOP,
                        help="Exclusive UTC stop of the frozen prefix (default: %(default)s).")
    parser.add_argument("--stop", type=date.fromisoformat, required=True, help="Exclusive UTC delivery date.")
    args = parser.parse_args()
    prepare(args.prefix, args.fresh, args.inputs, args.previous_panel, args.frozen, args.outdir,
            stop=args.stop, prefix_stop=args.prefix_stop)


if __name__ == "__main__":
    main()
