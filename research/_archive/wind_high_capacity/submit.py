"""Submit one physical dev arm without bundling the working checkout."""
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
from research.wind_early_max.submit import PIN, HUB, source

NAME = "wind_high_capacity"


def bundle(fixture, diagnostic=False):
    data = fixture.read_bytes()
    digest = ("0f742d97e34adef8faffe9da2411fdab8513c6c2f5fc2edea42d09ac5fa870b6" if diagnostic else
              "f850c48eec6b93e4b7df7516f07ca08c85202fedb52390738bd00666528503b3")
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError("Opening cohort or backfill changed")
    files = {p:source(PIN,p) for p in ("bot/_v1_core.py","bot/_v2_core.py","bot/features.py")}
    shared = "sf_harness/problems/wind_revision_agreement.py"
    files[shared] = source("96dd512",shared)
    registry = "sf_harness/problems/__init__.py"
    code = source(PIN,registry)
    marker = b'        "live_market": LiveMarketProblem(),'
    if code.count(marker)!=1:
        raise ValueError("Unexpected pinned registry")
    files[registry] = code.replace(marker,marker+b'\n        "wind_high_capacity": WindHighCapacity(),')+(
        b'\nfrom sf_harness.problems.wind_high_capacity import WindHighCapacity\n')
    files["sf_harness/problems/wind_high_capacity.py"] = Path(__file__).with_name("problem.py").read_bytes()
    files["sf_harness/problems/wind_high_capacity_inputs.json"] = data
    if diagnostic:
        files["sf_harness/problems/wind_capacity_conditioning.py"] = Path(__file__).with_name("conditioning.py").read_bytes()
        files[registry] = files[registry].replace(marker,marker+b'\n        "wind_capacity_conditioning": WindConditioning(),')
        files[registry] += b'\nfrom sf_harness.problems.wind_capacity_conditioning import WindConditioning\n'
    out = io.BytesIO()
    with tarfile.open(fileobj=out,mode="w") as archive:
        for path,contents in sorted(files.items()):
            item = tarfile.TarInfo(path)
            item.size = len(contents)
            archive.addfile(item,io.BytesIO(contents))
    return base64.b64encode(gzip.compress(out.getvalue(),mtime=0)).decode()


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("arm",choices=["native","bias","off","on","conditioning","raw","da_bias","paired_native"])
    parser.add_argument("fixture",type=Path)
    parser.add_argument("--baseline")
    args = parser.parse_args()
    if (args.arm in ("off","on","paired_native")) != bool(args.baseline):
        parser.error("Supply the bias control ID for the matched flag-off and flag-on jobs")
    strategy = {"native":"Native","bias":"Bias","off":"HighCapacity","on":"HighCapacity","conditioning":"Native","paired_native":"Native","raw":"RawDA","da_bias":"DABias"}[args.arm]
    diagnostic = args.arm in ("conditioning","raw","da_bias","paired_native")
    module = "wind_capacity_conditioning" if args.arm in ("raw","da_bias") else NAME
    spec = dict(kind="eval",zone="dev",dataset="full",problem="wind_capacity_conditioning" if diagnostic else NAME,
                strategy=f"sf_harness.problems.{module}:{strategy}",baseline=args.baseline,
                params={"high_capacity":args.arm=="on"} if args.arm in ("off","on") else {},
                note="wind-high-capacity/"+args.arm,causality_check=True,timeout=600,
                bundle_tar_gz_b64=bundle(args.fixture,diagnostic))
    print(remote_eval.api_request(HUB,"POST","/api/jobs",spec)["job_id"])
