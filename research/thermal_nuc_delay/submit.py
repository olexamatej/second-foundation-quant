"""Submit the NUC delay-predictability audit as a dev job (job-scoped registry; the shared one is untouched)."""
import base64, gzip, io, subprocess, sys, tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import remote_eval

EXTRA = ["sf_harness/problems/notice_delay_audit.py", "sf_harness/problems/_thermal_live_feeds.py",
         "sf_harness/strategies/notice_delay_model.py"]


def bundle():
    files = subprocess.check_output(["git", "archive", "HEAD", "bot", "sf_harness"], cwd=ROOT)
    with tarfile.open(fileobj=io.BytesIO(files)) as a:
        src = {m.name: a.extractfile(m).read() for m in a if m.isfile() and m.name.endswith(".py")}
    for name in EXTRA:
        src[name] = (ROOT / name).read_bytes()
    reg, marker = "sf_harness/problems/__init__.py", b'        "live_market": LiveMarketProblem(),'
    assert src[reg].count(marker) == 1
    src[reg] = src[reg].replace(marker, marker + b'\n        "notice_delay_audit": NoticeDelayAudit(),') + \
        b"\nfrom sf_harness.problems.notice_delay_audit import NoticeDelayAudit\n"
    data = io.BytesIO()
    with tarfile.open(mode="w", fileobj=data) as a:
        for name, c in sorted(src.items()):
            info = tarfile.TarInfo(name); info.size = len(c); a.addfile(info, io.BytesIO(c))
    return base64.b64encode(gzip.compress(data.getvalue(), mtime=0)).decode()


if __name__ == "__main__":
    r = remote_eval.api_request(remote_eval.DEFAULT_HUB, "POST", "/api/jobs", {
        "kind": "eval", "problem": "notice_delay_audit", "dataset": "full", "zone": "dev",
        "strategy": "sf_harness.strategies.notice_delay_model:STRATEGY", "params": {},
        "note": "nuc-delay-predictability", "causality_check": True, "timeout": 900, "bundle_tar_gz_b64": bundle(),
    })
    print(r["job_id"])
