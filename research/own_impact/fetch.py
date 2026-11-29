"""GET-only refresh of released live day-ahead curves + our pnl.jsonl (read-only scp from sf-vm).

  uv run python -I research/own_impact/fetch.py [--from 2025-05-16]

Reuses research/scripts/live_impact/cache/curves_*.json (never writes there); new days go to
research/own_impact/cache/curves_<day>.json. Never calls any write endpoint; 1 request / 4 s, <= 30 days per run, stops on the first 429.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "kit"))
from sf_hackathon_client import APIError, GameClient  # noqa: E402

CACHE = HERE / "cache"
SHARED = ROOT / "research/scripts/live_impact/cache"
URL = os.environ.get("SF_HACKATHON_API_URL", "https://hackathon.ana.secfo.dev")
KEYFILE = Path("/home/dev/.t3/userdata/secrets/files/c034e9e496b4b984686e4c27e55472f3")
VM = "sf-vm:/srv/hackathon/apps/second-foundation-quant/runs/live/"


def have(d: date) -> bool:
    for c in (CACHE, SHARED):
        f = c / f"curves_{d}.json"
        if f.exists():
            try:
                if json.loads(f.read_text())["days"][0].get("available"):
                    return True
            except (ValueError, KeyError, IndexError):
                pass
    return False


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="start", default="2025-01-01")
    ap.add_argument("--max-days", type=int, default=30)  # per run; live bot shares the rate limit
    a = ap.parse_args()
    CACHE.mkdir(exist_ok=True)
    for f in ("pnl.jsonl", "bot.jsonl"):
        try:
            subprocess.run(["scp", "-q", "-o", "ConnectTimeout=10", VM + f, str(CACHE / f) + ".tmp"], check=True, timeout=60)
            (CACHE / (f + ".tmp")).replace(CACHE / f)
        except (subprocess.SubprocessError, OSError) as exc:
            print(f"scp {f} failed ({type(exc).__name__}), using cached copy")
    key = os.environ.get("SF_HACKATHON_API_KEY") or KEYFILE.read_text().strip()
    days = sorted({json.loads(x)["day"] for x in (CACHE / "pnl.jsonl").read_text().splitlines()})
    last = date.fromisoformat(days[-1])
    d, n = date.fromisoformat(a.start), 0
    with GameClient(URL, key, timeout=20.0, max_retries=0) as c:
        while d <= last and n < a.max_days:
            if not have(d):
                try:
                    cv = c.get_day_ahead_curves(delivery_from=d, delivery_to=d + timedelta(days=1))
                except APIError as exc:
                    if exc.status_code == 429:
                        print("429 -> stop this run (leave headroom for the live bot)")
                        break
                    raise
                dd = cv.get("days") or []
                if dd and dd[0].get("available") and cv.get("products"):
                    (CACHE / f"curves_{d}.json").write_text(json.dumps(cv, default=str))
                    n += 1
                else:
                    print("not available", d)
                time.sleep(4.0)
            d += timedelta(days=1)
    print(f"fetched {n} new curve days; pnl last day {last}")


if __name__ == "__main__":
    main()
