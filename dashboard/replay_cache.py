"""Persistent replay cache. Entries point to original sf-harness runs."""

from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path

import pandas as pd

from sf_harness.problems.live_market import PRICE, SETTLEMENT


def _feed_json(digest, value) -> None:
    digest.update(json.dumps(value, sort_keys=True, default=str, separators=(",", ":")).encode())
    digest.update(b"\n")


def _file_identity(path: Path) -> tuple[int, ...] | None:
    try:
        stat = path.stat()
    except FileNotFoundError:
        return None
    return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns


def replay_key(split, snapshot: dict, history: Path) -> str:
    """Hash the effective test prices, gate briefs, and warm-up inputs of one batch."""
    root = Path(__file__).resolve().parents[1]
    digest = hashlib.sha256(b"live-replay-v1\n")
    _feed_json(digest, snapshot)
    _feed_json(digest, {k: v for k, v in os.environ.items() if k.startswith(("SF_V2", "SF_V3", "SF_V4"))})
    sources = sorted(
        path for directory in ("bot", "sf_harness", "kit/sf_hackathon_client")
        for path in (root / directory).rglob("*.py")
        if not path.name.startswith("test_")
    )
    for path in [*sources, root / "uv.lock"]:
        _feed_json(digest, [str(path.relative_to(root)), hashlib.sha256(path.read_bytes()).hexdigest()])
    for path in sorted([*history.rglob("manifest.json"), *history.rglob("*.parquet")]):
        _feed_json(digest, [str(path.relative_to(history)), _file_identity(path)])
    # Optional v4 inputs are outside the archive when explicitly enabled.
    if os.environ.get("SF_V4_CONF") not in (None, "", "0") or os.environ.get("SF_V4_CROWD") not in (None, "", "0"):
        from bot.strategy_v4 import ROOT, config_from_env

        cfg = config_from_env()
        if cfg.conf:
            path = Path(cfg.conf_pred) if cfg.conf_pred else ROOT / "runs/research/v4" / f"pred_{cfg.base}.parquet"
            _feed_json(digest, _file_identity(path))
        if cfg.crowd:
            _feed_json(digest, _file_identity(Path(cfg.crowd_file)))
    for gates in (split.train_df["gate"], split.test_df["gate"].iloc[::24]):
        _feed_json(digest, len(gates))
        for gate in gates:
            _feed_json(digest, gate.brief)
            _feed_json(digest, len(gate.spreads))
            digest.update(pd.util.hash_pandas_object(gate.spreads, index=False).to_numpy().tobytes())
    prices = split.test_df[["delivery_utc", PRICE, SETTLEMENT]]
    digest.update(pd.util.hash_pandas_object(prices, index=False).to_numpy().tobytes())
    return digest.hexdigest()


def cache_entry(runs: Path, key: str, bot: str) -> Path:
    return runs / "cache" / key / f"{bot}.json"


def cached_run(entry: Path) -> str | None:
    try:
        run_id = json.loads(entry.read_text(encoding="utf-8"))["run_id"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if isinstance(run_id, str) and re.fullmatch(r"\d{8}T\d{6}Z_dev_(?:bot_(?:active|v[0-9]+[a-z]*(?:_[a-z0-9]+)*)|live_oracle)_[0-9a-f]{6}", run_id):
        return run_id
    return None
