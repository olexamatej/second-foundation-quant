"""Run the repo's remote_eval CLI with a two-file coverage overlay."""

from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
PIN = "8b774cb6822c96e2963fbfbdf4bcc63aaacd08a9"
sys.path.insert(0, str(ROOT / "scripts"))
import remote_eval  # loads the existing .env for the authenticated child

with tempfile.TemporaryDirectory() as work:
    stage = Path(work)
    scripts = stage / "scripts"
    problems = stage / "sf_harness/problems"
    scripts.mkdir()
    problems.mkdir(parents=True)
    shutil.copyfile(ROOT / "scripts/remote_eval.py", scripts / "remote_eval.py")
    shutil.copyfile(ROOT / "sf_harness/problems/wind_vintage_coverage.py", problems / "wind_vintage_coverage.py")
    text = subprocess.check_output(["git","show",PIN+":sf_harness/problems/__init__.py"],cwd=ROOT,text=True)
    marker = '        "live_market": LiveMarketProblem(),'
    assert text.count(marker) == 1
    registry = text.replace(marker,marker+'\n        "wind_vintage_coverage": WindVintageCoverage(),')
    (problems / "__init__.py").write_text(registry+"\nfrom sf_harness.problems.wind_vintage_coverage import WindVintageCoverage\n")
    subprocess.run([sys.executable, str(scripts / "remote_eval.py"), "--hub", "https://sf-eval.krejzac.cz",
                    "eval", "--dataset", "full", "--problem", "wind_vintage_coverage",
                    "--strategy", "sf_harness.problems.wind_vintage_coverage:RequiredHours",
                    "--note", "wind-vintage-coverage-pinned", "--causality-check", "--timeout", "240"], check=True)
