"""Extend the existing pinned physical dev bundle with the quarter-hour feature."""
import argparse
import base64
import gzip
import hashlib
import io
from pathlib import Path
import sys
import tarfile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/"scripts")]
import remote_eval
from research.wind_high_capacity.submit import HUB, bundle as physical_bundle


def bundle(cohort, quarter):
    raw = quarter.read_bytes()
    if hashlib.sha256(raw).hexdigest()!="063cade6fbc3ec235b924cb14084f0f983e8dc3635a9c25e2c4a29cd925aa9f0":
        raise ValueError("Quarter-hour fixture changed")
    prior = base64.b64decode(physical_bundle(cohort,diagnostic=True))
    with tarfile.open(fileobj=io.BytesIO(prior),mode="r:gz") as archive:
        files = {item.name:archive.extractfile(item).read() for item in archive}
    for path,digest in (("wind_high_capacity.py","cec6e3f7175d2c5d5b953aaa540fdce0c2b64ac8997dce0027e1688e6c272d23"),
                        ("wind_capacity_conditioning.py","20066dc4547ad6f76ac25308098cb77a63731f6415b260b33af9047786a0c265")):
        if hashlib.sha256(files["sf_harness/problems/"+path]).hexdigest()!=digest:
            raise ValueError("Prior physical adapter changed")
    registry = "sf_harness/problems/__init__.py"
    marker = b'        "wind_high_capacity": WindHighCapacity(),'
    if files[registry].count(marker)!=1:
        raise ValueError("Unexpected problem registry")
    files[registry] = files[registry].replace(marker,marker+b'\n        "wind_quarter_ramp": WindQuarter(),')
    files[registry] += b'\nfrom sf_harness.problems.wind_quarter_ramp import WindQuarter\n'
    files["sf_harness/problems/wind_quarter_ramp.py"] = Path(__file__).with_name("problem.py").read_bytes()
    files["sf_harness/problems/wind_quarter_inputs.json"] = raw
    output = io.BytesIO()
    with tarfile.open(fileobj=output,mode="w") as archive:
        for name,content in sorted(files.items()):
            item = tarfile.TarInfo(name)
            item.size = len(content)
            archive.addfile(item,io.BytesIO(content))
    return base64.b64encode(gzip.compress(output.getvalue(),mtime=0)).decode()


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("arm",choices=["native","off","on"])
    parser.add_argument("cohort",type=Path)
    parser.add_argument("quarter",type=Path)
    parser.add_argument("--baseline")
    args = parser.parse_args()
    if (args.arm!="native")!=bool(args.baseline):
        parser.error("Supply the independent native baseline for off and on")
    strategy = "Native" if args.arm=="native" else "QuarterRamp"
    job = remote_eval.api_request(HUB,"POST","/api/jobs",dict(kind="eval",zone="dev",dataset="full",
        problem="wind_quarter_ramp",strategy=f"sf_harness.problems.wind_quarter_ramp:{strategy}",
        params={} if args.arm=="native" else {"quarter_ramp":args.arm=="on"},baseline=args.baseline,
        note="wind-quarter-ramp/"+args.arm,causality_check=True,timeout=600,
        bundle_tar_gz_b64=bundle(args.cohort,args.quarter)))
    print(job["job_id"])
