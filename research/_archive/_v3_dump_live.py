"""Read-only dump of live DA curves + round data per settled day, for research/_v3_live_impact.py.

Only GET calls, one day per call, >= 1.1 s apart. Skips days already on disk. Needs SF_HACKATHON_API_KEY, so it is
run by the thread that owns the key (not by research threads).

  uv run python research/_v3_dump_live.py --from 2025-01-02 --to 2025-01-20
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "kit"))

from sf_hackathon_client import APIError, GameClient  # noqa: E402

OUT = ROOT / "runs" / "live" / "diag"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="d0", type=date.fromisoformat, default=date(2025, 1, 2))
    ap.add_argument("--to", dest="d1", type=date.fromisoformat, required=True)
    a = ap.parse_args()
    with GameClient("https://hackathon.ana.secfo.dev", os.environ["SF_HACKATHON_API_KEY"], timeout=5,
                    max_retries=1, max_retry_delay=1.0) as c:
        d = a.d0
        while d <= a.d1:
            for name, fn in (("curves", c.get_day_ahead_curves), ("round_data", c.get_round_data)):
                path = OUT / f"{name}_{d.isoformat()}.json"
                if path.exists():
                    continue
                try:
                    out = fn(delivery_from=d, delivery_to=d + timedelta(days=1))
                    path.write_text(json.dumps(out, default=str))
                    print(name, d, "ok")
                except APIError as exc:
                    print(name, d, f"{exc.status_code} {exc.code}")
                time.sleep(1.1)
            d += timedelta(days=1)


if __name__ == "__main__":
    main()
