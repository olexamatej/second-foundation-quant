"""GET-only: live forecasts + outage notices per delivery day (2025-01-01..argv[1]). Never calls a write endpoint.

Writes research/scripts/live_impact/cache_feeds/{forecasts,notices}_<day>.json.
Notices include post-gate revisions; filter published_utc <= gate before use.
"""
from __future__ import annotations

import json
import os
import sys
import time
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "kit"))
from sf_hackathon_client import GameClient  # noqa: E402

URL = os.environ.get("SF_HACKATHON_API_URL", "https://hackathon.ana.secfo.dev")
CACHE = Path(__file__).parent / "cache_feeds"


def main() -> None:
    CACHE.mkdir(exist_ok=True)
    last = date.fromisoformat(sys.argv[1])
    with GameClient(URL, os.environ["SF_HACKATHON_API_KEY"], timeout=30.0, max_retries=3) as c:
        d = date(2025, 1, 1)
        while d <= last:
            for kind, fn in (("forecasts", c.get_forecasts), ("notices", c.get_outage_notices)):
                p = CACHE / f"{kind}_{d}.json"
                if p.exists():
                    continue
                try:
                    r = fn(delivery_from=d, delivery_to=d + timedelta(days=1))
                    p.write_text(json.dumps(r, default=str))
                    print(kind, d, len(r.get("rows", [])), flush=True)
                except Exception as e:  # keep going; report gaps
                    print("ERR", kind, d, repr(e)[:200], flush=True)
                time.sleep(0.2)
            d += timedelta(days=1)


if __name__ == "__main__":
    main()
