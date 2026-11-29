"""GET-only, spaced 1.1 s: released DA curves for 60 MW days missing from data/orders_decode/curves and
data/sf_mayjun/curves, 2025-07-31..2026-07-20, into /tmp/sf_r8/curves. Key never printed."""
import json, os, sys, time
from datetime import date, timedelta
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "kit"))
from sf_hackathon_client import GameClient
KEY = os.environ.get("SF_HACKATHON_API_KEY") or Path.home().joinpath(".config/sf-hackathon/api_key").read_text().strip()
OUT = Path("/tmp/sf_r8/curves")
HAVE = [ROOT / "data/orders_decode/curves", ROOT / "data/sf_mayjun/curves", OUT]
d, end = date(2025, 7, 31), date(2026, 7, 20)
with GameClient("https://hackathon.ana.secfo.dev", KEY, timeout=60.0, max_retries=3) as c:
    while d <= end:
        if not any((h / f"curves_{d}.json").exists() for h in HAVE):
            cv = c.get_day_ahead_curves(delivery_from=d, delivery_to=d + timedelta(days=1))
            if (cv.get("days") or [{}])[0].get("available") and cv.get("products"):
                (OUT / f"curves_{d}.json").write_text(json.dumps(cv, default=str)); print("ok", d, flush=True)
            else:
                print("na", d, flush=True)
            time.sleep(1.1)
        d += timedelta(days=1)
