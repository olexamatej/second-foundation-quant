"""Prepare an immutable gate-feature fixture or submit one arm to the failover dev hub."""
import argparse
import base64
import gzip
import hashlib
import io
from pathlib import Path
import subprocess
import sys
import tarfile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"scripts")]
import remote_eval
from prepare import features

PIN = "8b774cb6822c96e2963fbfbdf4bcc63aaacd08a9"
PROBLEM = "wind_revision_agreement"
HUB = "https://sf-eval.krejzac.cz"


def pinned(path):
    return subprocess.check_output(["git","show",f"{PIN}:{path}"],cwd=ROOT)


def overlay(fixture):
    registry = "sf_harness/problems/__init__.py"
    marker = b'        "live_market": LiveMarketProblem(),'
    base = pinned(registry)
    assert base.count(marker)==1
    files = {p:pinned(p) for p in ("bot/_v1_core.py","bot/_v2_core.py","bot/features.py")}
    files[registry] = base.replace(marker,marker+b'\n        "wind_revision_agreement": WindAgreement(),')
    files[registry] += b'\nfrom sf_harness.problems.wind_revision_agreement import WindAgreement\n'
    module = f"sf_harness/problems/{PROBLEM}.py"
    files[module] = (ROOT/module).read_bytes()
    files["sf_harness/problems/wind_revision_inputs.json"] = fixture.read_bytes()
    out = io.BytesIO()
    with tarfile.open(fileobj=out,mode="w") as tf:
        for path,content in sorted(files.items()):
            item=tarfile.TarInfo(path)
            item.size=len(content)
            tf.addfile(item,io.BytesIO(content))
    return base64.b64encode(gzip.compress(out.getvalue(),mtime=0)).decode()


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("arm",choices=["prepare","native","off","on"])
    parser.add_argument("fixture",type=Path)
    parser.add_argument("--baseline")
    args=parser.parse_args()
    if args.arm=="prepare":
        if (ROOT/"bot/features.py").read_bytes()!=pinned("bot/features.py"):
            parser.error("Preparation requires the pinned gate feature implementation")
        data=features(ROOT/"research/scripts/live_impact/cache_feeds")
        args.fixture.write_bytes(data)
        print("Input SHA-256",hashlib.sha256(data).hexdigest())
    else:
        if (args.arm!="native") != bool(args.baseline):
            parser.error("Provide baseline for off and on only")
        strategy="Native" if args.arm=="native" else "Agreement"
        result=remote_eval.api_request(HUB,"POST","/api/jobs", dict(
            kind="eval",problem=PROBLEM,dataset="full",zone="dev",strategy=f"sf_harness.problems.{PROBLEM}:{strategy}",
            params={} if args.arm=="native" else {"agreement":args.arm=="on"},baseline=args.baseline,
            note=f"wind-revision-agreement-mw/{args.arm}",causality_check=True,timeout=600,
            bundle_tar_gz_b64=overlay(args.fixture)))
        print(result["job_id"])
