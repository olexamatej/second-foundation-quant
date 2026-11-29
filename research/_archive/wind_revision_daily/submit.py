"""Prepare the forecast fixture and submit the three narrow dev arms."""
import argparse
import base64
import gzip
import hashlib
import io
from pathlib import Path
import subprocess
import sys
import tarfile

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
import remote_eval
from coverage import START, STOP
from research.wind_revision_value.prepare import fixture

PIN="8b774cb6822c96e2963fbfbdf4bcc63aaacd08a9"
NAME="wind_revision_daily"
HUB="https://sf-eval.krejzac.cz"


def pinned(revision, path):
    return subprocess.check_output(["git","show",f"{revision}:{path}"],cwd=ROOT)


def overlay(fixture_path, envelope=False):
    files={p:pinned(PIN,p) for p in ("bot/_v1_core.py","bot/_v2_core.py","bot/features.py",
                                        "sf_harness/problems/live_market.py","bot/backtest.py")}
    shared="sf_harness/problems/wind_revision_agreement.py"
    files[shared]=pinned("96dd512",shared)
    registry="sf_harness/problems/__init__.py"
    marker=b'        "live_market": LiveMarketProblem(),'
    code=pinned(PIN,registry)
    assert code.count(marker)==1
    files[registry]=code.replace(marker,marker+b'\n        "wind_revision_daily": WindDailyValue(),')+(
        b'\nfrom sf_harness.problems.wind_revision_daily import WindDailyValue\n')
    if envelope:
        extra = "sf_harness/problems/wind_provider_envelope.py"
        files[extra] = (ROOT/extra).read_bytes()
        files[registry] = files[registry].replace(b'"wind_revision_daily": WindDailyValue()', b'"wind_revision_daily": EnvelopeDiagnostics()')
        files[registry] += b'\nfrom sf_harness.problems.wind_provider_envelope import EnvelopeDiagnostics\n'
    module=f"sf_harness/problems/{NAME}.py"
    files[module]=(ROOT/module).read_bytes()
    files["sf_harness/problems/wind_daily_inputs.json"]=fixture_path.read_bytes()
    out=io.BytesIO()
    with tarfile.open(fileobj=out,mode="w") as tar:
        for path,data in sorted(files.items()):
            item=tarfile.TarInfo(path)
            item.size=len(data)
            tar.addfile(item,io.BytesIO(data))
    return base64.b64encode(gzip.compress(out.getvalue(),mtime=0)).decode()


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("arm",choices=["prepare","native","off","muted","envelope"])
    parser.add_argument("fixture",type=Path)
    parser.add_argument("--baseline")
    args=parser.parse_args()
    if args.arm=="prepare":
        if (ROOT/"bot/features.py").read_bytes()!=pinned(PIN,"bot/features.py"):
            raise ValueError("Preparation requires the pinned gate feature code")
        data=fixture(ROOT/"research/scripts/live_impact/cache_feeds", START, (STOP-START).days)
        args.fixture.write_bytes(data)
        print("Fixture SHA-256",hashlib.sha256(data).hexdigest())
    else:
        if (args.arm!="native")!=bool(args.baseline):
            parser.error("Pass native baseline for the off and muted arms")
        strategy="Native" if args.arm in ("native","envelope") else "MuteDailyMean"
        job=remote_eval.api_request(HUB,"POST","/api/jobs",dict(kind="eval",zone="dev",dataset="full",
            problem=NAME,strategy=f"sf_harness.problems.{NAME}:{strategy}",baseline=args.baseline,
            params={} if args.arm in ("native","envelope") else {"mute_daily_mean":args.arm=="muted"},
            note="wind-revision-daily-later/"+args.arm,causality_check=True,timeout=600,
            bundle_tar_gz_b64=overlay(args.fixture,args.arm=="envelope")))
        print(job["job_id"])
