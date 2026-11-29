"""Submit a single registered arm with only its pinned model dependencies and two gate-only fixtures."""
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
sys.path.insert(0,str(ROOT/"scripts"))
import remote_eval

PIN = "8b774cb6822c96e2963fbfbdf4bcc63aaacd08a9"
HUB = "https://sf-eval.krejzac.cz"
NAME = "wind_nonlinear_tail"


def source(ref,path):
    return subprocess.check_output(["git","show",f"{ref}:{path}"],cwd=ROOT)


def overlay(early,winter,margin=False):
    files = {p:source(PIN,p) for p in ("bot/_v1_core.py","bot/_v2_core.py","bot/features.py",
                                         "sf_harness/problems/live_market.py","bot/backtest.py")}
    for slug, ref in (("wind_revision_agreement","96dd512"),("wind_revision_daily","89ad3ed"),("wind_early_max","88dc2c4")):
        path = "sf_harness/problems/"+slug+".py"
        files[path] = source(ref,path)
    for path, name, digest in (
        (early,"wind_early_max_inputs","72a51da086fa46368f5a4663b7aba2d2fe1275c0151bb14c8a47fdcd64d3a3a5"),
        (winter,"wind_daily_inputs","06ff0d3e89ab56f130ba1a5bcf44052384cdd5d2c538cba9d3e4b377d230eb33")):
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest()!=digest:
            raise ValueError("Fixture differs from registered input")
        files["sf_harness/problems/"+name+".json"] = data
    registry="sf_harness/problems/__init__.py"
    code=source(PIN,registry)
    marker=b'        "live_market": LiveMarketProblem(),'
    assert code.count(marker)==1
    files[registry]=code.replace(marker,marker+b'\n        "wind_nonlinear_tail": WindNonlinearTail(),')+(
        b'\nfrom sf_harness.problems.wind_nonlinear_tail import WindNonlinearTail\n')
    if margin:
        diagnostic = "sf_harness/problems/wind_tail_margin.py"
        files[diagnostic] = (ROOT/diagnostic).read_bytes()
        files[registry] = files[registry].replace(b'"wind_nonlinear_tail": WindNonlinearTail()', b'"wind_nonlinear_tail": MarginDiagnostics()')
        files[registry] += b'\nfrom sf_harness.problems.wind_tail_margin import MarginDiagnostics\n'
    module="sf_harness/problems/"+NAME+".py"
    files[module]=(ROOT/module).read_bytes()
    out=io.BytesIO()
    with tarfile.open(fileobj=out,mode="w") as archive:
        for path,content in sorted(files.items()):
            item=tarfile.TarInfo(path)
            item.size=len(content)
            archive.addfile(item,io.BytesIO(content))
    return base64.b64encode(gzip.compress(out.getvalue(),mtime=0)).decode()


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("arm",choices=["native","off","constant","on","margin"])
    parser.add_argument("early_fixture",type=Path)
    parser.add_argument("winter_fixture",type=Path)
    parser.add_argument("--baseline")
    args=parser.parse_args()
    if (args.arm!="native")!=bool(args.baseline):
        parser.error("Pass the native baseline to off, constant and on")
    strategy={"native":"Native","off":"NonlinearTail","on":"NonlinearTail","constant":"ConstantBias","margin":"Native"}[args.arm]
    params={"tail_model":args.arm=="on"} if args.arm in ("off","on") else {}
    job=remote_eval.api_request(HUB,"POST","/api/jobs",dict(kind="eval",zone="dev",dataset="full",
        problem=NAME,strategy=f"sf_harness.problems.{NAME}:{strategy}",params=params,baseline=args.baseline,
        note="wind-nonlinear-tail/"+args.arm,causality_check=True,timeout=600,
        bundle_tar_gz_b64=overlay(args.early_fixture,args.winter_fixture,args.arm=="margin")))
    print(job["job_id"])
