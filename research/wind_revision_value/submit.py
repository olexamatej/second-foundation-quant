"""Submit only the pinned MW head, study modules and an outcome-free job fixture."""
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
from prepare import fixture
import remote_eval

PIN = "8b774cb6822c96e2963fbfbdf4bcc63aaacd08a9"
BASE = "96dd512"
PROBLEM = "wind_revision_value"
HUB = "https://sf-eval.krejzac.cz"


def source(rev, path):
    return subprocess.check_output(["git","show",f"{rev}:{path}"],cwd=ROOT)


def bundle(path):
    sources = {p:source(PIN,p) for p in ("bot/_v1_core.py","bot/_v2_core.py","bot/features.py")}
    registry = "sf_harness/problems/__init__.py"
    code = source(PIN,registry)
    marker = b'        "live_market": LiveMarketProblem(),'
    assert code.count(marker)==1
    sources[registry] = code.replace(marker,marker+b'\n        "wind_revision_value": WindRevisionValue(),') + (
        b'\nfrom sf_harness.problems.wind_revision_value import WindRevisionValue\n')
    shared = "sf_harness/problems/wind_revision_agreement.py"
    sources[shared] = source(BASE,shared)
    module = f"sf_harness/problems/{PROBLEM}.py"
    sources[module] = (ROOT/module).read_bytes()
    sources["sf_harness/problems/wind_revision_value_inputs.json"] = path.read_bytes()
    out = io.BytesIO()
    with tarfile.open(fileobj=out,mode="w") as archive:
        for name,content in sorted(sources.items()):
            member = tarfile.TarInfo(name)
            member.size = len(content)
            archive.addfile(member,io.BytesIO(content))
    return base64.b64encode(gzip.compress(out.getvalue(),mtime=0)).decode()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("arm",choices=["prepare","native","off","muted"])
    parser.add_argument("path",type=Path)
    parser.add_argument("--baseline")
    args = parser.parse_args()
    if args.arm=="prepare":
        if (ROOT/"bot/features.py").read_bytes()!=source(PIN,"bot/features.py"):
            parser.error("Preparation requires the pinned gate feature implementation")
        data=fixture(ROOT/"research/scripts/live_impact/cache_feeds")
        args.path.write_bytes(data)
        print("Fixture SHA-256",hashlib.sha256(data).hexdigest())
    else:
        if (args.arm!="native")!=bool(args.baseline):
            parser.error("Pass a native baseline for both matched arms")
        strategy = "Native" if args.arm=="native" else "RevisionMute"
        result = remote_eval.api_request(HUB,"POST","/api/jobs",dict(
            kind="eval",zone="dev",dataset="full",problem=PROBLEM,
            strategy=f"sf_harness.problems.{PROBLEM}:{strategy}",baseline=args.baseline,
            params={} if args.arm=="native" else {"mute":args.arm=="muted"},
            note="wind-revision-value/"+args.arm,causality_check=True,timeout=600,
            bundle_tar_gz_b64=bundle(args.path)))
        print(result["job_id"])
