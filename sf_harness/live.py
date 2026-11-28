"""Live day-ahead loop: one tick = one market day, and a bid always goes out.

The strategy's actions go out when it returns a finite array of the right length within the deadline;
otherwise the fallback's (default `naive`); if that fails too, zeros (abstain). Every tick is one JSONL
row in runs/live/; rewriting runs/live/ACTIVE.json swaps the strategy from the next tick. `ReplayExchange` replays offline days through the same loop (dry run before the
market opens); a real exchange copies `TemplateExchange`.
"""

from __future__ import annotations

import importlib
import json
import time
from collections.abc import Iterator
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Protocol

import numpy as np
import pandas as pd

from sf_harness.core import DatasetSplit, Strategy, harness_home, resolve_params
from sf_harness.evaluator import EvalTimeoutError, _wall_timeout
from sf_harness.strategies import get_strategy


@dataclass
class Tick:
    day: str  # delivery day we bid on
    split: DatasetSplit  # train_df = every row known now; test_df = the delivery day's rows, target NaN
    limit: float  # volume cap for this day


class Exchange(Protocol):
    def ticks(self) -> Iterator[Tick]:
        """Yield one Tick as soon as a day's data arrives; return when the market closes."""
        ...

    def submit(self, tick: Tick, actions: np.ndarray) -> dict[str, Any]:
        """Send the actions, capped at tick.limit, in the exchange's order format; return fields to log."""
        ...


def _actions(strategy: Strategy, split: DatasetSplit, params: dict[str, Any]) -> tuple[np.ndarray | None, str]:
    out = np.asarray(strategy.fit_predict(split, params), dtype=float)
    if out.ndim == 0 or len(out) != len(split.test_df):
        return None, f"{strategy.name}: {out.shape} actions for {len(split.test_df)} rows"
    if not np.isfinite(out).all():
        return None, f"{strategy.name}: non-finite actions"
    return out, ""


def decide(
    tick: Tick, strategy: Strategy, params: dict[str, Any], fallback: Strategy, deadline_s: int
) -> tuple[np.ndarray, str, str]:
    """(actions, source, error): the strategy within the deadline, else the fallback, else abstain."""
    try:
        with _wall_timeout(deadline_s):
            out, err = _actions(strategy, tick.split, params)
        if out is not None:
            return out, strategy.name, ""
    except EvalTimeoutError:
        err = f"{strategy.name}: over the {deadline_s}s deadline"
    except Exception as exc:
        err = f"{strategy.name}: {type(exc).__name__}: {exc}"
    try:
        out, fb_err = _actions(fallback, tick.split, resolve_params(fallback, None))
        if out is not None:
            return out, fallback.name, err
        err += f" | {fb_err}"
    except Exception as exc:
        err += f" | {fallback.name}: {type(exc).__name__}: {exc}"
    return np.zeros(len(tick.split.test_df)), "abstain", err


def load_active(path: Path) -> tuple[Strategy, dict[str, Any]]:
    """Strategy + params from ACTIVE.json; a `module:Class` spec is re-imported so edits take effect."""
    spec = json.loads(path.read_text())
    name = spec["strategy"]
    if ":" in name:
        importlib.reload(importlib.import_module(name.split(":", 1)[0]))
    strategy = get_strategy(name)
    return strategy, resolve_params(strategy, spec.get("params"))


def run_live(
    exchange: Exchange,
    strategy_spec: str,
    params: dict[str, Any] | None,
    fallback: Strategy,
    deadline_s: int = 40,
    log_dir: Path | None = None,
) -> Path:
    """Bid every tick until the exchange closes; return the JSONL log path.

    `<log_dir>/ACTIVE.json` holds the running strategy. Rewrite it to swap: the next tick loads it,
    and a load that fails keeps the previous strategy and logs the error.
    """
    log_dir = log_dir or harness_home() / "runs" / "live"
    log_dir.mkdir(parents=True, exist_ok=True)
    active = log_dir / "ACTIVE.json"
    active.write_text(json.dumps({"strategy": strategy_spec, "params": params or {}}, indent=1) + "\n")
    strategy, params = load_active(active)
    seen = active.stat().st_mtime_ns
    log_path = log_dir / f"{datetime.now(timezone.utc):%Y%m%dT%H%M%S}_{strategy.name}.jsonl"
    print(f"live log: {log_path}\nswap: rewrite {active}")
    for tick in exchange.ticks():
        swap = ""
        if active.exists() and active.stat().st_mtime_ns != seen:
            seen = active.stat().st_mtime_ns
            try:
                strategy, params = load_active(active)
                swap = strategy.name
            except Exception as exc:
                swap = f"FAILED, kept {strategy.name}: {type(exc).__name__}: {exc}"
        t0 = time.monotonic()
        actions, source, err = decide(tick, strategy, params, fallback, deadline_s)
        decide_s = time.monotonic() - t0
        try:
            info = exchange.submit(tick, actions) or {}
        except Exception as exc:
            info = {"submit_error": f"{type(exc).__name__}: {exc}"}
        row = {
            "utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "day": tick.day,
            "source": source,
            "swap": swap,
            "error": err,
            "decide_s": round(decide_s, 2),
            "limit": tick.limit,
            "n_rows": len(actions),
            "n_active": int(np.count_nonzero(actions)),
            **info,
        }
        with log_path.open("a") as f:
            f.write(json.dumps(row, default=str) + "\n")
        flag = " SUBMIT FAILED" if "submit_error" in info else ""
        flag += f" | SWAP {swap}" if swap else ""
        extra = " ".join(f"{k}={v}" for k, v in info.items())
        print(f"{tick.day} | {source:10s} | {decide_s:5.1f}s | limit={tick.limit:g} | {extra}{flag}"
              + (f" | {err}" if err else ""))
    return log_path


class ReplayExchange:
    """Dry run on offline data: the zone's test days, one per tick, each day's truth hidden until submit."""

    def __init__(self, problem: Any, zone: str = "dev", limit: float = 1.0, days: int | None = None) -> None:
        self.problem, self.zone, self.limit, self.days = problem, zone, limit, days
        self.cum_pnl = 0.0
        self._truth: DatasetSplit | None = None

    def ticks(self) -> Iterator[Tick]:
        split = self.problem.load_split(self.zone)
        p, test = int(split.rows_per_period), split.test_df
        hidden = [c for c in test.columns if c not in (split.time_col, *split.feature_cols)]
        for d in range(len(test) // p)[: self.days]:
            known = pd.concat([split.train_df, test.iloc[: d * p]], ignore_index=True)
            day = test.iloc[d * p : (d + 1) * p].reset_index(drop=True)
            self._truth = replace(split, train_df=known, test_df=day)
            masked = day.copy()
            masked[hidden] = np.nan
            yield Tick(str(day[split.time_col].iloc[0]), replace(split, train_df=known, test_df=masked), self.limit)

    def submit(self, tick: Tick, actions: np.ndarray) -> dict[str, Any]:
        pnl = float(self.problem.score(self._truth, actions).period_scores.sum())
        self.cum_pnl += pnl
        return {"pnl": round(pnl, 2), "cum_pnl": round(self.cum_pnl, 2)}


class TemplateExchange:
    """Copy to `<name>.py`, fill in from the organisers' API docs, run with `--exchange module:Class`.

    Read the URL and token from environment variables, never from the repo.
    """

    def __init__(self, problem: Any) -> None:
        self.problem = problem  # target_col, time_col, feature_cols, rows_per_period for the split

    def ticks(self) -> Iterator[Tick]:
        raise NotImplementedError(
            "Poll or subscribe until the next day's data arrives; build DatasetSplit('submission', "
            "train=<all history incl. today's revealed rows>, test=<delivery day rows, target NaN>) and "
            "yield Tick(day, split, limit=<current volume cap from the API or the published schedule>). "
            "When the cap varies, also put it in a test_df column (and in the adapter's offline split) so "
            "`act` can size on it. Return when the market closes."
        )

    def submit(self, tick: Tick, actions: np.ndarray) -> dict[str, Any]:
        raise NotImplementedError(
            "Convert actions to the exchange's orders (price/volume per product), clip volume to "
            "tick.limit, send before gate closure, and return what to log (order id, last settled PnL)."
        )
