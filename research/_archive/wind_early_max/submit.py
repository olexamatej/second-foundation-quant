"""Build a minimal gate-feature fixture or submit a single pinned remote dev arm."""
import argparse
import base64
import gzip
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tarfile

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"scripts")]
import remote_eval
from research.wind_early_max.cohort import TRAIN, TEST
from research.wind_revision_value.prepare import fixture
from bot.features import PROVIDERS

PIN = "8b774cb6822c96e2963fbfbdf4bcc63aaacd08a9"
HUB = "https://sf-eval.krejzac.cz"
NAME = "wind_early_max"


def source(rev,path):
    return subprocess.check_output(["git","show",f"{rev}:{path}"],cwd=ROOT)


def prepare(cohort):
    cache = ROOT/"research/scripts/live_impact/cache_feeds"
    days = {}
    for start,stop in (TRAIN,TEST):
        days.update(json.loads(fixture(cache,start,(stop-start).days)))
    for date,entry in days.items():
        feed = json.loads((cache/f"forecasts_{date}.json").read_bytes())
        issue = pd.Timestamp(date,tz="UTC")-pd.Timedelta(hours=21)
        raw = pd.DataFrame([r for r in feed["rows"] if r["technology"]=="wind"])
        early = raw[pd.to_datetime(raw.create_date_utc,utc=True)==issue].copy()
        early["hour"] = pd.to_datetime(early.value_date_utc,utc=True).dt.floor("h")
        table = early.groupby(["hour","forecaster"]).value_mw.mean().unstack()[list(PROVIDERS)]
        if table.shape!=(24,4) or table.isna().any().any():
            raise ValueError(f"Missing earlier provider at {date}")
        entry["previous_max"] = table.max(axis=1).tolist()
    return json.dumps({"cohort":cohort,"days":days},separators=(",",":"),allow_nan=False).encode()


def bundle(path):
    files = {p:source(PIN,p) for p in ("bot/_v1_core.py","bot/_v2_core.py","bot/features.py")}
    shared = "sf_harness/problems/wind_revision_agreement.py"
    files[shared] = source("96dd512",shared)
    registry = "sf_harness/problems/__init__.py"
    code = source(PIN,registry)
    marker = b'        "live_market": LiveMarketProblem(),'
    assert code.count(marker)==1
    files[registry] = code.replace(marker,marker+b'\n        "wind_early_max": WindEarlyMax(),')+(
        b'\nfrom sf_harness.problems.wind_early_max import WindEarlyMax\n')
    module = f"sf_harness/problems/{NAME}.py"
    files[module] = (ROOT/module).read_bytes()
    files["sf_harness/problems/wind_early_max_inputs.json"] = path.read_bytes()
    out = io.BytesIO()
    with tarfile.open(fileobj=out,mode="w") as archive:
        for name,content in sorted(files.items()):
            item = tarfile.TarInfo(name)
            item.size = len(content)
            archive.addfile(item,io.BytesIO(content))
    return base64.b64encode(gzip.compress(out.getvalue(),mtime=0)).decode()


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("arm",choices=["prepare","native","off","on"])
    parser.add_argument("fixture",type=Path)
    parser.add_argument("--cohort",type=Path)
    parser.add_argument("--baseline")
    args=parser.parse_args()
    if args.arm=="prepare":
        if not args.cohort or (ROOT/"bot/features.py").read_bytes()!=source(PIN,"bot/features.py"):
            parser.error("Prepare with the pinned gate feature implementation and --cohort")
        data=prepare(json.loads(args.cohort.read_bytes()))
        args.fixture.write_bytes(data)
        print("Gate-feature SHA-256",hashlib.sha256(data).hexdigest())
    else:
        if (args.arm!="native")!=bool(args.baseline):
            parser.error("Use --baseline only for off/on")
        strategy="Native" if args.arm=="native" else "EarlierMaximum"
        job=remote_eval.api_request(HUB,"POST","/api/jobs",dict(kind="eval",zone="dev",dataset="full",
            problem=NAME,strategy=f"sf_harness.problems.{NAME}:{strategy}",baseline=args.baseline,
            params={} if args.arm=="native" else {"use_earlier_maximum":args.arm=="on"},
            note="wind-early-max/"+args.arm,causality_check=True,timeout=600,
            bundle_tar_gz_b64=bundle(args.fixture)))
        print(job["job_id"])
