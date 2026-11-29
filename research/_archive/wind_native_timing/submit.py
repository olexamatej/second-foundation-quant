"""Submit pinned physical wind comparisons via the ordinary authenticated dev job API."""

import argparse
import base64
import gzip
import io
from pathlib import Path
import subprocess
import sys
import tarfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import remote_eval

PIN = "8b774cb6822c96e2963fbfbdf4bcc63aaacd08a9"
PROBLEM = "wind_native_timing"


def bundle():
    # Build the job-scoped registry from the exact reference, without changing the shared adapter registry.
    files = subprocess.check_output(["git", "archive", PIN, "bot", "sf_harness"], cwd=ROOT)
    with tarfile.open(fileobj=io.BytesIO(files)) as archive:
        sources = {m.name: archive.extractfile(m).read() for m in archive if m.isfile() and m.name.endswith(".py")}
    for folder in ("problems", "strategies"):
        name = f"sf_harness/{folder}/{PROBLEM}.py"
        sources[name] = (ROOT / name).read_bytes()
    registry = "sf_harness/problems/__init__.py"
    marker = b'        "live_market": LiveMarketProblem(),'
    assert sources[registry].count(marker) == 1
    sources[registry] = sources[registry].replace(marker, marker + b'\n        "wind_native_timing": WindNativeTiming(),')
    sources[registry] += b'\nfrom sf_harness.problems.wind_native_timing import WindNativeTiming\n'
    data = io.BytesIO()
    with tarfile.open(mode="w", fileobj=data) as archive:
        for name, contents in sorted(sources.items()):
            info = tarfile.TarInfo(name)
            info.size = len(contents)
            archive.addfile(info, io.BytesIO(contents))
    return base64.b64encode(gzip.compress(data.getvalue(), mtime=0)).decode()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("arm", choices=["native", "off", "on"])
    parser.add_argument("--baseline")
    args = parser.parse_args()
    if (args.arm != "native") != bool(args.baseline):
        parser.error("Use --baseline for both matched arms only")
    strategy = "Native" if args.arm == "native" else "RampTiming"
    result = remote_eval.api_request(remote_eval.DEFAULT_HUB, "POST", "/api/jobs", {
        "kind": "eval", "problem": PROBLEM, "dataset": "full", "zone": "dev",
        "strategy": f"sf_harness.strategies.wind_native_timing:{strategy}",
        "params": {} if args.arm == "native" else {"wind_ramp_timing": args.arm == "on"},
        "baseline": args.baseline, "note": "wind-native-timing-one-slope/" + args.arm,
        "causality_check": True, "timeout": 600, "bundle_tar_gz_b64": bundle(),
    })
    print(result["job_id"])
