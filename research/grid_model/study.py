"""Run the pinned component study on the VM with a resumable chronological split."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
from contextlib import contextmanager
from pathlib import Path

import fcntl
import numpy as np
import pandas as pd

from research.grid_model import component_evals, curve_features, panel
from sf_harness.store import load_summary
from sf_harness.strategies import grid_fit


TARGETS = (
    "demand_mw",
    "solar_mw",
    "wind_mw",
    "nuclear_offer_mw",
    "other_thermal_mw",
    "fossil_cleared_mw",
    "flex_cleared_mw",
    "da",
    "settlement",
)
DEFAULT_SELECTION_DAYS = 262
_HOURS = 24


@contextmanager
def _pending(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".part")
    os.close(fd)
    temporary = Path(name)
    try:
        yield temporary
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def _write_json(path: Path, value: dict) -> None:
    with _pending(path) as temporary:
        body = json.dumps(value, indent=2, allow_nan=False) + "\n"
        temporary.write_text(body, encoding="utf-8")


def _read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _digest(path: Path) -> str:
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def _manifest_digest(entries) -> str:
    h = hashlib.sha256()
    for name, path in entries:
        h.update(f"{name}\0{_digest(path)}\n".encode())
    return h.hexdigest()


def _provenance(official: Path, feeds: Path, runs_dir: Path, selection_days: int) -> dict:
    days = pd.date_range(panel.START, panel.STOP, inclusive="left", tz="UTC")
    if not 0 < selection_days < len(days):
        raise ValueError("Selection and confirmation each require at least one delivery day.")

    inputs = [("official/manifest.json", official / "manifest.json")]
    for offset, day in enumerate(days.strftime("%Y-%m-%d")):
        name = f"{day}.json.gz"
        inputs.append((f"official/{name}", official / name))
        feed_types = ("curves", "truth", "quotes", "notices") if offset % 3 == 0 else ("curves",)
        for label in feed_types:
            name = f"{day}-{label}.json.gz"
            inputs.append((f"feeds/{name}", feeds / name))

    package = Path(grid_fit.__file__).resolve().parents[1]
    model_files = sorted((package / "strategies").glob("grid_*.py"))
    scoring_modules = ("core.py", "evaluator.py", "stats.py", "store.py")
    scoring_files = [package / name for name in scoring_modules]
    panel_dependencies = [
        package / "problems" / "round2_official.py",
        package.parent / "bot" / "impact.py",
    ]
    study_modules = (__file__, panel.__file__, curve_features.__file__, component_evals.__file__)
    study_files = [Path(name) for name in study_modules]
    source_files = model_files + scoring_files + panel_dependencies + study_files
    sources = [(path.name, path) for path in source_files]
    return {
        "schema": 1,
        "game": panel.GAME,
        "start_utc": days[0].isoformat(),
        "selection_stop_utc_exclusive": days[selection_days].isoformat(),
        "stop_utc_exclusive": pd.Timestamp(panel.STOP, tz="UTC").isoformat(),
        "input_sha256": _manifest_digest(inputs),
        "code_sha256": _manifest_digest(sources),
        "runs_dir": str(runs_dir.resolve()),
        "selection_days": selection_days,
        "targets": list(TARGETS),
    }


def _cached_frame(path: Path, key: dict, build) -> pd.DataFrame:
    metadata = path.with_suffix(".json")
    if path.is_file() and metadata.is_file():
        cached = _read_json(metadata)
        if cached["key"] == key and cached["sha256"] == _digest(path):
            return pd.read_parquet(path)
    frame = build()
    with _pending(path) as temporary:
        frame.to_parquet(temporary)
    _write_json(metadata, {"key": key, "sha256": _digest(path)})
    return frame


def _checkpoint(path: Path, key: dict, target: str, phase: str, runs_dir: Path) -> dict | None:
    if not path.is_file():
        return None
    saved = _read_json(path)
    report = saved["report"]
    if saved["key"] != key or report["target"] != target:
        raise ValueError(f"Checkpoint provenance mismatch at {path}.")
    evidence = [report["baseline"]]
    if phase == "selection":
        evidence.extend(report["groups"].values())
        if report["combined"] is not None:
            evidence.append(report["combined"])
    else:
        evidence.append(report["candidate"])
    for trial in evidence:
        summary = load_summary(trial["run_id"], runs_dir=runs_dir)
        if summary["problem"] != f"grid_component_{target}_{phase}" or summary["zone"] != "dev":
            raise ValueError(f"Wrong canonical trial for checkpoint {path}.")
        if summary["mean_score"] != -trial["daily_mae"]:
            raise ValueError(f"Canonical score differs from checkpoint {path}.")
        gate = summary["gate"]
        if gate is not None:
            expected = {
                "delta": gate["raw_delta"],
                "t": gate["t_stat"],
                "t_required": gate["z_required"],
                "bootstrap_lower": gate["bootstrap_p5"],
                "gate_alpha": gate["alpha"],
            }
            if any(trial.get(metric) != value for metric, value in expected.items()):
                raise ValueError(f"Canonical gate differs from checkpoint {path}.")
    return report


def _append_prediction(frame: pd.DataFrame, target: str, groups: list[str]) -> None:
    prediction = np.asarray(grid_fit.predict_component(frame, target, groups), dtype=float)
    if prediction.shape != (len(frame),):
        raise ValueError(f"Unexpected prediction shape {prediction.shape} for {target}.")
    frame[grid_fit.TARGET_HATS[target]] = prediction


def _selection(
    raw: pd.DataFrame,
    provenance: dict,
    outdir: Path,
    runs_dir: Path,
    *,
    resume_only: bool,
) -> dict:
    days = provenance["selection_days"]
    work = raw.iloc[: days * _HOURS].copy()
    selected = {}
    for target in TARGETS:
        path = outdir / "configs" / f"{target}.json"
        report = _checkpoint(path, provenance, target, "selection", runs_dir)
        if report is None:
            if resume_only:
                raise ValueError(f"Frozen study is missing a selection checkpoint at {path}.")
            _, report = component_evals.evaluate_component(work, target, days, outdir, runs_dir)
            _write_json(path, {"key": provenance, "report": report})
            print(f"Selection complete for {target}", flush=True)
        selected[target] = report["frozen_groups"]
        if not resume_only:
            _append_prediction(work, target, selected[target])
    return {"provenance": provenance, "selection_days": days, "groups": selected}


def _with_predictions(raw: pd.DataFrame, groups: dict[str, list[str]]) -> pd.DataFrame:
    full = raw.copy()
    for target in TARGETS:
        _append_prediction(full, target, groups[target])
    return full


def _confirmation(frame: pd.DataFrame, frozen: dict, outdir: Path, runs_dir: Path) -> None:
    work = frame.drop(columns=[grid_fit.TARGET_HATS[target] for target in TARGETS])
    for target in TARGETS:
        path = outdir / "confirmations" / f"{target}.json"
        report = _checkpoint(path, frozen, target, "confirmation", runs_dir)
        groups = frozen["groups"][target]
        if report is None:
            report = component_evals.confirm_component(
                work, target, frozen["selection_days"], groups, outdir, runs_dir
            )
            _write_json(path, {"key": frozen, "report": report})
            print(f"Confirmation complete for {target}", flush=True)
        hat = grid_fit.TARGET_HATS[target]
        work[hat] = frame[hat]


def _run(args: argparse.Namespace) -> None:
    outdir, runs_dir = args.outdir, args.runs_dir
    frozen_path = outdir / "frozen.json"
    if args.confirmation_only and not frozen_path.is_file():
        raise ValueError(f"Complete selection before running confirmation at {outdir}.")

    provenance = _provenance(args.official, args.feeds, runs_dir, args.selection_days)
    identity = outdir / "study.json"
    if identity.is_file():
        if _read_json(identity) != provenance:
            raise ValueError(f"Study input, code, split, or runs directory differs at {outdir}.")
    else:
        _write_json(identity, provenance)

    raw = _cached_frame(
        outdir / "panel.parquet", provenance, lambda: panel.load_panel(args.official, args.feeds)
    )
    expected = pd.date_range(panel.START, panel.STOP, inclusive="left", freq="h", tz="UTC")
    if not raw.index.equals(expected):
        raise ValueError("The cached panel does not match the pinned UTC delivery grid.")

    has_frozen = frozen_path.is_file()
    frozen = _selection(raw, provenance, outdir, runs_dir, resume_only=has_frozen)
    if has_frozen:
        if _read_json(frozen_path) != frozen:
            raise ValueError(f"Frozen group configuration differs from checkpoints at {outdir}.")
    else:
        _write_json(frozen_path, frozen)
    frame = _cached_frame(
        outdir / "panel_predictions.parquet",
        frozen,
        lambda: _with_predictions(raw, frozen["groups"]),
    )
    if not args.selection_only:
        _confirmation(frame, frozen, outdir, runs_dir)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--official", type=Path, required=True)
    parser.add_argument("--feeds", type=Path, required=True)
    parser.add_argument("--outdir", type=Path, required=True)
    parser.add_argument("--runs-dir", type=Path, required=True)
    parser.add_argument("--selection-days", type=int, default=DEFAULT_SELECTION_DAYS)
    phase = parser.add_mutually_exclusive_group()
    phase.add_argument("--selection-only", action="store_true")
    phase.add_argument("--confirmation-only", action="store_true")
    args = parser.parse_args()

    args.outdir.mkdir(parents=True, exist_ok=True)
    with (args.outdir / ".study.lock").open("a") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        _run(args)


if __name__ == "__main__":
    main()
