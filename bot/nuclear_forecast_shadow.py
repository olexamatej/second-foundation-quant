"""Record the nuclear price forecast after the live writer logs an accepted book."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from queue import Full, Queue
from threading import Thread
from time import monotonic, sleep

LIVE_DIR = Path(__file__).resolve().parents[1] / "runs" / "live"
RECEIPT_LOG = LIVE_DIR / "bot.jsonl"
FORECAST_LOG = LIVE_DIR / "nuclear_day_ahead.jsonl"
RECEIPT_TIMEOUT = 20.0
TAIL_BYTES = 256 * 1024
_pending = Queue(maxsize=1)
_worker: Thread | None = None


def enqueue(brief, spreads) -> None:
    """Queue an opening snapshot without fitting or waiting on the order path."""
    global _worker
    if not brief.get("delivery_day"):
        return
    stamp = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    try:
        _pending.put_nowait((stamp, dict(brief), spreads))
    except Full:
        return
    if _worker is None or not _worker.is_alive():
        _worker = Thread(target=_run, name="nuclear-price-forecast", daemon=True)
        _worker.start()


def _accepted_receipt(day: str, round_id: str | None, after: str) -> dict | None:
    try:
        with RECEIPT_LOG.open("rb") as log:
            start = max(0, log.seek(0, 2) - TAIL_BYTES)
            log.seek(start)
            if start:
                log.readline()
            lines = log.read().splitlines()
    except FileNotFoundError:
        return None
    for line in reversed(lines):
        try:
            row = json.loads(line)
        except (UnicodeError, ValueError):
            continue
        if (
            row.get("day") == day
            and (round_id is None or row.get("round") == round_id)
            and row.get("utc", "") >= after
            and row.get("revision") is not None
            and not row.get("dry_run")
        ):
            return row
    return None


def _record(stamp: str, brief: dict, spreads) -> None:
    day = str(brief["delivery_day"])
    round_id = brief.get("round_id")
    round_id = str(round_id) if round_id else None
    until = monotonic() + RECEIPT_TIMEOUT
    while (receipt := _accepted_receipt(day, round_id, stamp)) is None:
        if monotonic() >= until:
            return
        sleep(0.25)

    row = {
        "day": day,
        "round": receipt.get("round"),
        "revision": receipt["revision"],
        "strategy": receipt.get("strategy"),
        "gate_utc": str(brief.get("simulated_gate_at") or ""),
        "logged_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    try:
        from bot.nuclear_day_ahead import forecast

        prices = forecast(brief, spreads)
        row["hours"] = json.loads(prices.to_json(orient="records", date_format="iso", double_precision=12))
    except (OSError, ValueError, KeyError, TypeError) as error:
        row["forecast_error"] = type(error).__name__
    with FORECAST_LOG.open("a", encoding="utf-8") as destination:
        destination.write(json.dumps(row, separators=(",", ":"), allow_nan=False) + "\n")


def _run() -> None:
    while True:
        item = _pending.get()
        try:
            _record(*item)
        except Exception as error:
            print(f"nuclear price forecast: {type(error).__name__}", flush=True)
        finally:
            _pending.task_done()
