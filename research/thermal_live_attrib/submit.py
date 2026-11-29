"""Submit the thermal-nuc on/off pair on the live-with-feeds panels as dev jobs (job-scoped registry, shared one untouched).

usage: submit.py {full,sept} {on,off} [--baseline RUN_ID]
Bundle = git archive HEAD (bot, sf_harness) + the working-tree problem/strategy/feed files + a registry patch.
"""
import argparse, base64, gzip, io, subprocess, sys, tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import remote_eval

PANELS = {"full": ("thermal_live_full", "2025-01-01"), "sept": ("thermal_live_sept", "2025-09-01"),
          "nofeeds": ("thermal_live_nofeeds", "2025-01-01")}
EXTRA = ["sf_harness/problems/thermal_live_replay.py", "sf_harness/problems/_thermal_live_feeds.py",
         "sf_harness/strategies/thermal_nuc_attrib.py"]


def bundle():
    files = subprocess.check_output(["git", "archive", "HEAD", "bot", "sf_harness"], cwd=ROOT)
    with tarfile.open(fileobj=io.BytesIO(files)) as a:
        src = {m.name: a.extractfile(m).read() for m in a if m.isfile() and m.name.endswith(".py")}
    for name in EXTRA:
        src[name] = (ROOT / name).read_bytes()
    reg = "sf_harness/problems/__init__.py"
    marker = b'        "live_market": LiveMarketProblem(),'
    assert src[reg].count(marker) == 1
    add = b'\n        "thermal_live_full": ThermalLiveReplay("thermal_live_full", date(2025, 1, 1)),' \
          b'\n        "thermal_live_sept": ThermalLiveReplay("thermal_live_sept", date(2025, 9, 1)),' \
          b'\n        "thermal_live_nofeeds": ThermalLiveReplay("thermal_live_nofeeds", date(2025, 1, 1), False),'
    src[reg] = src[reg].replace(marker, marker + add) + \
        b"\nfrom datetime import date\nfrom sf_harness.problems.thermal_live_replay import ThermalLiveReplay\n"
    data = io.BytesIO()
    with tarfile.open(mode="w", fileobj=data) as a:
        for name, c in sorted(src.items()):
            info = tarfile.TarInfo(name); info.size = len(c); a.addfile(info, io.BytesIO(c))
    return base64.b64encode(gzip.compress(data.getvalue(), mtime=0)).decode()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("panel", choices=PANELS); p.add_argument("arm", choices=["on", "off"]); p.add_argument("--baseline")
    a = p.parse_args()
    problem, _ = PANELS[a.panel]
    r = remote_eval.api_request(remote_eval.DEFAULT_HUB, "POST", "/api/jobs", {
        "kind": "eval", "problem": problem, "dataset": "full", "zone": "dev",
        "strategy": "sf_harness.strategies.thermal_nuc_attrib:STRATEGY",
        "params": {"thermal": a.arm == "on"}, "baseline": a.baseline,
        "note": f"thermal-nuc-attrib-live-feeds/{a.panel}/{a.arm}",
        "causality_check": True, "timeout": 1800, "bundle_tar_gz_b64": bundle(),
    })
    print(r["job_id"])
