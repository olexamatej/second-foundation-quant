"""Adversarial tests: every guardrail gets a strategy that tries to get past it.

Run from the sf-harness root: `uv run --frozen python -m unittest discover -s tests -t .`
"""

from __future__ import annotations

import contextlib
import io
import os
import tempfile
import unittest
from typing import Any

import numpy as np

from sf_harness.cli import main
from sf_harness.core import DatasetSplit
from sf_harness.evaluator import (
    HOLDOUT_BUDGET,
    SELECT_BUDGET,
    CausalityViolationError,
    HoldoutLockedError,
    SelectBudgetError,
    run_evaluation,
)
from sf_harness.problems import get_problem
from sf_harness.strategies import get_strategy
from sf_harness.strategies.template import CandidateStrategy


class _Strat:
    """Minimal strategy: subclasses set `predict`."""

    name = "attacker"
    DEFAULTS: dict[str, Any] = {}

    def fit_predict(self, split: DatasetSplit, params: dict[str, Any]) -> np.ndarray:
        return np.asarray(self.predict(split), dtype=float)


class FutureTarget(_Strat):
    """Bids the next hour's settle price V[t+1]."""

    def predict(self, s: DatasetSplit) -> np.ndarray:
        v = s.test_df[s.target_col].to_numpy(float)
        return np.append(v[1:], v[-1])


class SameHourTarget(_Strat):
    """Reads V[t] itself, without declaring ORACLE."""

    def predict(self, s: DatasetSplit) -> np.ndarray:
        return s.test_df[s.target_col].to_numpy(float) - 1.0


class TomorrowFeature(_Strat):
    """Uses the signal one period ahead (not known at today's gate closure)."""

    def predict(self, s: DatasetSplit) -> np.ndarray:
        p = s.rows_per_period
        sig = s.test_df["Signal"].to_numpy(float)
        return 50.0 + np.append(sig[p:], np.zeros(p))


class ClearingLeak(_Strat):
    """Reads the same-hour clearing price C, a scoring column that is not in feature_cols."""

    def predict(self, s: DatasetSplit) -> np.ndarray:
        c = s.test_df["Clearing"].to_numpy(float)
        vhat = s.train_df[s.target_col].mean() + 0.8 * s.test_df["Signal"].to_numpy(float)
        return np.where(vhat - 1.0 > c, c, 0.0)


class LegitLagged(_Strat):
    """Causal: today's signal (day-ahead known) + yesterday's clearing price. Must pass."""

    def predict(self, s: DatasetSplit) -> np.ndarray:
        p = s.rows_per_period
        full_c = np.concatenate([s.train_df["Clearing"].to_numpy(float), s.test_df["Clearing"].to_numpy(float)])
        c_lag = full_c[len(s.train_df) - p : len(full_c) - p]
        return np.maximum(c_lag + 0.8 * s.test_df["Signal"].to_numpy(float) - 1.0, 0.0)


class OwnChampion(CandidateStrategy):
    """A user's strategy saved under sf_harness/strategies/, run at its (tuned) DEFAULTS."""

    name = "own_champion"

    def signal(self, split: DatasetSplit, params: dict[str, Any]) -> np.ndarray:
        return np.full(len(split.test_df), float(split.train_df[split.target_col].mean()))


OwnChampion.__module__ = "sf_harness.strategies.own_champion"


def _quiet_main(argv: list[str]) -> tuple[int, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(argv)
    return code, out.getvalue() + err.getvalue()


class GuardTest(unittest.TestCase):
    def setUp(self) -> None:
        self._old_home = os.environ.get("SF_HARNESS_HOME")
        os.environ["SF_HARNESS_HOME"] = tempfile.mkdtemp(prefix="sf-guards-")
        self.prob = get_problem("auction_sim")

    def tearDown(self) -> None:
        if self._old_home is None:
            os.environ.pop("SF_HARNESS_HOME", None)
        else:
            os.environ["SF_HARNESS_HOME"] = self._old_home

    def ev(self, strategy: Any, **kw: Any) -> Any:
        return run_evaluation(self.prob, strategy, **kw)[0]

    # --- causality probe -------------------------------------------------------------------
    def test_probe_catches_every_leak(self) -> None:
        for attacker in (FutureTarget(), SameHourTarget(), TomorrowFeature(), ClearingLeak()):
            with self.subTest(attacker=type(attacker).__name__):
                with self.assertRaises(CausalityViolationError):
                    self.ev(attacker)

    def test_probe_passes_causal_strategies(self) -> None:
        for strat in (LegitLagged(), get_strategy("naive"), get_strategy("zero")):
            with self.subTest(strategy=type(strat).__name__):
                self.assertTrue(self.ev(strat).causality_checked)

    def test_no_causality_check_is_search_only(self) -> None:
        for zone in ("select", "holdout"):
            with self.subTest(zone=zone):
                with self.assertRaises(ValueError):
                    self.ev(ClearingLeak(), zone=zone, check_causality=False, unlock_holdout=True)

    # --- budgets ---------------------------------------------------------------------------
    def test_only_builtins_are_free_references(self) -> None:
        self.assertTrue(self.ev(get_strategy("naive"), zone="select").reference)
        own = self.ev(OwnChampion(), zone="select")
        self.assertFalse(own.reference)
        self.assertEqual(own.select_runs_so_far, 1)

    def test_select_budget_runs_out(self) -> None:
        base = self.ev(get_strategy("zero"), zone="select").run_id
        for i in range(SELECT_BUDGET):
            self.ev(get_strategy("naive"), zone="select", baseline_run_id=base, note=str(i))
        with self.assertRaises(SelectBudgetError):
            self.ev(get_strategy("naive"), zone="select", baseline_run_id=base)

    def test_holdout_locked_and_budgeted(self) -> None:
        with self.assertRaises(HoldoutLockedError):
            self.ev(get_strategy("naive"), zone="holdout")
        base = self.ev(get_strategy("zero"), zone="holdout", unlock_holdout=True).run_id
        for _ in range(HOLDOUT_BUDGET):
            self.ev(get_strategy("naive"), zone="holdout", unlock_holdout=True, baseline_run_id=base)
        with self.assertRaises(HoldoutLockedError):
            self.ev(get_strategy("naive"), zone="holdout", unlock_holdout=True, baseline_run_id=base)

    def test_budget_ignores_runs_dir(self) -> None:
        tmp = tempfile.mkdtemp(prefix="sf-other-runs-")
        base = self.ev(get_strategy("zero"), zone="select").run_id
        self.ev(get_strategy("naive"), zone="select", baseline_run_id=base, runs_dir=tmp)
        self.assertEqual(self.ev(OwnChampion(), zone="select").select_runs_so_far, 2)

    # --- oracle ----------------------------------------------------------------------------
    def test_oracle_runs_are_search_only(self) -> None:
        with self.assertRaises(ValueError):
            self.ev(get_strategy("oracle"), zone="select")
        with self.assertRaises(ValueError):
            self.ev(OwnChampion(), zone="select", params={"oracle_signal": True})

    def test_oracle_runs_stay_off_leaderboard(self) -> None:
        o1 = self.ev(get_strategy("oracle"))
        o2 = self.ev(OwnChampion(), params={"oracle_signal": True})
        _, board = _quiet_main(["leaderboard"])
        self.assertNotIn(o1.run_id, board)
        self.assertNotIn(o2.run_id, board)

    def test_ablate_never_flips_oracle_signal(self) -> None:
        mod = type("M", (), {})  # register OwnChampion so the CLI can load it by spec
        import sys

        sys.modules["sf_guard_mod"] = mod  # type: ignore[assignment]
        mod.OwnChampion = OwnChampion  # type: ignore[attr-defined]
        code, out = _quiet_main(["ablate", "--problem", "auction_sim", "--strategy", "sf_guard_mod:OwnChampion"])
        self.assertEqual(code, 0, out)
        self.assertNotIn("oracle_signal", out)
        code, out = _quiet_main(
            ["ablate", "--problem", "auction_sim", "--strategy", "sf_guard_mod:OwnChampion", "--flags", "oracle_signal"]
        )
        self.assertNotEqual(code, 0)

    # --- leaderboard -----------------------------------------------------------------------
    def test_champion_only_on_select_pass(self) -> None:
        def champs() -> list[str]:
            _, board = _quiet_main(["leaderboard"])
            return [line for line in board.splitlines() if line.strip().startswith("*")]

        naive = self.ev(get_strategy("naive"), zone="select")
        self.assertEqual(champs(), [], "an ungated reference is not a champion")
        fail = self.ev(get_strategy("naive"), zone="select", baseline_run_id=naive.run_id)
        self.assertFalse(fail.gate["passed"])  # identical run, Δ = 0
        self.assertEqual(champs(), [], "a GATE FAIL is not a champion")
        win = self.ev(get_strategy("zero"), zone="select", baseline_run_id=naive.run_id)
        if win.gate["passed"]:
            self.assertEqual(len(champs()), 1)
            self.assertIn(win.run_id, champs()[0])


if __name__ == "__main__":
    unittest.main()
