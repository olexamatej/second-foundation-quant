"""End-to-end README Quickstart on auction_sim, driven through `sf_harness.cli.main` like a user would.

Run from the sf-harness root: `uv run --frozen python -m unittest discover -s tests -t .`
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import re
import shutil
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

from sf_harness.cli import main

CANDIDATE = textwrap.dedent(
    '''
    import numpy as np

    from sf_harness.strategies.robust import walk_forward
    from sf_harness.strategies.template import CandidateStrategy

    FEE = 1.0  # auction_sim default fee


    class WalkForwardCandidate(CandidateStrategy):
        name = "wf_cand"

        def signal(self, split, params):
            X = lambda df: np.c_[np.ones(len(df)), df["Signal"]]
            fit = lambda known: np.linalg.lstsq(X(known), known[split.target_col], rcond=None)[0]
            predict = lambda beta, block: X(block) @ beta
            sig = walk_forward(split, fit, predict)
            return sig - 2.0 if params["use_new_mechanic"] else sig

        def act(self, signal, split, params):
            return np.where(signal - FEE > 0, signal - FEE, 0.0)
    '''
)
SPEC = "e2e_candidate_mod:WalkForwardCandidate"


class QuickstartE2E(unittest.TestCase):
    def setUp(self) -> None:
        self.home = tempfile.mkdtemp(prefix="sf-e2e-")
        self._old_home = os.environ.get("SF_HARNESS_HOME")
        os.environ["SF_HARNESS_HOME"] = self.home
        mod_dir = Path(self.home) / "mods"
        mod_dir.mkdir()
        (mod_dir / "e2e_candidate_mod.py").write_text(CANDIDATE, encoding="utf-8")
        sys.path.insert(0, str(mod_dir))
        self.mod_dir = str(mod_dir)

    def tearDown(self) -> None:
        sys.path.remove(self.mod_dir)
        sys.modules.pop("e2e_candidate_mod", None)
        if self._old_home is None:
            os.environ.pop("SF_HARNESS_HOME", None)
        else:
            os.environ["SF_HARNESS_HOME"] = self._old_home
        shutil.rmtree(self.home, ignore_errors=True)

    def cli(self, *argv: str, code: int | tuple[int, ...] = 0) -> str:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = main(list(argv))
        codes = code if isinstance(code, tuple) else (code,)
        self.assertIn(rc, codes, f"{argv} -> {rc}\nstdout:\n{out.getvalue()}\nstderr:\n{err.getvalue()}")
        return out.getvalue() + err.getvalue()

    def eval_json(self, *argv: str, code: int | tuple[int, ...] = 0) -> dict:
        out = self.cli("eval", "--problem", "auction_sim", *argv, "--json", code=code)
        return json.loads(out.strip().splitlines()[-1])

    def test_quickstart_flow(self) -> None:
        p = ("--problem", "auction_sim")

        # 1. discover
        out = self.cli("discover", *p, "--no-plots")
        self.assertTrue(Path(out.split(": ", 1)[1].strip()).exists())

        # 2. ladder: zero -> naive -> oracle (ceiling, search only)
        self.eval_json("--strategy", "zero")
        naive = self.eval_json("--strategy", "naive")
        oracle = self.eval_json("--strategy", "oracle")
        self.assertFalse(oracle["causality_checked"])

        # candidate (walk_forward signal) gated vs naive; first eval of a new hash runs the probe
        out = self.cli("eval", *p, "--strategy", SPEC, "--baseline", naive["run_id"], code=(0, 3))
        self.assertIn("[causal-ok]", out)
        self.assertIn("SIGNAL: t=", out)
        cand_id = re.search(r"^RUN (\S+)", out, re.M).group(1)

        # all flags off vs the same strategy -> [IDENTICAL]
        out = self.cli("eval", *p, "--strategy", SPEC, "--baseline", cand_id, code=(0, 3))
        self.assertIn("[IDENTICAL]", out)

        # oracle_signal: perfect V + our act (bid V - fee) buys exactly the net > 0 hours -> L1 = L2
        l1 = self.eval_json("--strategy", SPEC, "--params", '{"oracle_signal": true}')
        self.assertAlmostEqual(l1["extra_metrics"]["capture"], 1.0, places=6)
        self.assertAlmostEqual(l1["extra_metrics"]["total_PnL"], l1["extra_metrics"]["oracle_PnL"], places=3)

        # ablate the one flag
        out = self.cli("ablate", *p, "--strategy", SPEC)
        self.assertIn("=== ABLATE ADD", out)
        self.assertIn("use_new_mechanic", out)

        # 3. diagnose, doctor
        self.assertTrue(self.cli("diagnose", naive["run_id"], cand_id).strip())
        out = self.cli("doctor", *p, "--strategy", SPEC)
        self.assertIn("Doctor: PASS", out)

        # 5. leaderboard + ledger: oracle runs (built-in and oracle_signal) stay off the board
        board = self.cli("leaderboard")
        self.assertIn(cand_id, board)
        self.assertNotIn(oracle["run_id"], board)
        self.assertNotIn(l1["run_id"], board)
        self.assertIn("select=0/10", board)
        self.assertIn("ok", self.cli("ledger"))

        # 4. select: reference naive is free, a gated query consumes one
        sel_naive = self.cli("eval", *p, "--strategy", "naive", "--zone", "select")
        self.assertIn("select_runs=0", sel_naive)
        sel_naive_id = re.search(r"^RUN (\S+)", sel_naive, re.M).group(1)
        out = self.cli("eval", *p, "--strategy", SPEC, "--zone", "select", "--baseline", sel_naive_id, code=(0, 3))
        self.assertIn("select_runs=1", out)
        self.assertIn("[causal-ok]", out)
        self.assertIn("select=1/10", self.cli("leaderboard"))

        # holdout stays locked without --unlock-holdout
        out = self.cli("eval", *p, "--strategy", "naive", "--zone", "holdout", code=2)
        self.assertIn("LOCKED", out)
        self.assertFalse(any("holdout" in f.name for f in (Path(self.home) / "runs" / "summary").iterdir()))


if __name__ == "__main__":
    unittest.main()
