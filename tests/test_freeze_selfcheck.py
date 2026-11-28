"""freeze snapshot isolation, submission hook, selfcheck CLI, perturb/ablate smoke (stdlib unittest)."""

from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import tempfile
import textwrap
import unittest
import uuid
from pathlib import Path

from sf_harness.cli import main
from sf_harness.evaluator import run_evaluation
from sf_harness.freeze import freeze_run
from sf_harness.problems import get_problem
from sf_harness.strategies import get_strategy

_STRATEGY = """\
import numpy as np
{imports}

class Flagged:
    name = "flagged"
    DEFAULTS = {{"scale": 1.0, "boost": False}}

    def fit_predict(self, split, params):
        sig = split.test_df["Signal"].to_numpy(dtype=float)
        bid = 50.0 + {offset} + params["scale"] * sig + (2.0 if params["boost"] else 0.0)
        return np.where(sig > 0, bid, 0.0)
"""


class HarnessTest(unittest.TestCase):
    def setUp(self) -> None:
        self._old_home = os.environ.get("SF_HARNESS_HOME")
        self.home = Path(tempfile.mkdtemp())
        os.environ["SF_HARNESS_HOME"] = str(self.home)
        self._old_path = list(sys.path)

    def tearDown(self) -> None:
        sys.path[:] = self._old_path
        if self._old_home is None:
            os.environ.pop("SF_HARNESS_HOME", None)
        else:
            os.environ["SF_HARNESS_HOME"] = self._old_home

    def external_strategy(self, *, with_helper: bool) -> str:
        """Write a strategy module outside sf_harness/ (optionally importing a sibling helper); return its spec."""
        d = self.home / "ext"
        d.mkdir(exist_ok=True)
        tag = uuid.uuid4().hex[:8]
        if with_helper:
            (d / f"helper_{tag}.py").write_text("OFFSET = 1.0\n")
            imports, offset = f"from helper_{tag} import OFFSET", "OFFSET"
        else:
            imports, offset = "", "1.0"
        (d / f"strat_{tag}.py").write_text(_STRATEGY.format(imports=imports, offset=offset))
        sys.path.insert(0, str(d))
        return f"strat_{tag}:Flagged"

    def eval_search(self, spec: str) -> str:
        summary, _ = run_evaluation(
            get_problem("auction_sim"), get_strategy(spec), strategy_spec=spec, zone="search", check_causality=False
        )
        return summary.run_id

    def cli(self, *argv: str) -> int:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return main(list(argv))


class FreezeTest(HarnessTest):
    def test_naive_parity_and_submission(self) -> None:
        run_id = self.eval_search("naive")
        final = json.loads(freeze_run(run_id).read_text())
        dest = self.home / "final" / run_id
        self.assertTrue(final["parity_ok"])
        self.assertTrue((dest / "sf_harness" / "core.py").exists())
        self.assertEqual(final["frozen_source"], "sf_harness/strategies/baselines.py")
        self.assertEqual(final["submission"], "submission.csv")
        lines = (dest / "submission.csv").read_text().strip().splitlines()
        n_test = len(get_problem("auction_sim").load_split("search").test_df)
        self.assertEqual(lines[0], "Date,bid")
        self.assertEqual(len(lines) - 1, n_test)

    def test_external_strategy_is_copied(self) -> None:
        spec = self.external_strategy(with_helper=False)
        run_id = self.eval_search(spec)
        final = json.loads(freeze_run(run_id).read_text())
        self.assertEqual(final["frozen_source"], f"{spec.split(':')[0]}.py")

    def test_non_copied_helper_fails(self) -> None:
        run_id = self.eval_search(self.external_strategy(with_helper=True))
        with self.assertRaisesRegex(RuntimeError, "No module named .helper_"):
            freeze_run(run_id)


class CliTest(HarnessTest):
    def test_selfcheck_auction_sim(self) -> None:
        self.assertEqual(self.cli("selfcheck", "--problem", "auction_sim"), 0)

    def test_perturb_and_ablate(self) -> None:
        spec = self.external_strategy(with_helper=False)
        self.assertEqual(self.cli("perturb", "--problem", "auction_sim", "--strategy", spec), 0)
        self.assertEqual(self.cli("ablate", "--problem", "auction_sim", "--strategy", spec), 0)


if __name__ == "__main__":
    unittest.main()
