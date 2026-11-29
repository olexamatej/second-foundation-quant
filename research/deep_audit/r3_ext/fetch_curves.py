"""GET-only: released live DA curves 09-04..latest -> data/orders_decode/curves/. Key from env or ~/.config (never printed)."""
import json, os, sys, time
from datetime import date, timedelta
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "kit"))
from sf_hackathon_client import GameClient
KEY = os.environ.get("SF_HACKATHON_API_KEY") or Path.home().joinpath(".config/sf-hackathon/api_key").read_text().strip()
OUT = ROOT / "data/orders_decode/curves"
d = date.fromisoformat(sys.argv[1] if len(sys.argv) > 1 else "2025-09-04")
with GameClient("https://hackathon.ana.secfo.dev", KEY, timeout=60.0, max_retries=3) as c:
    while True:
        p = OUT / f"curves_{d}.json"
        if not p.exists():
            cv = c.get_day_ahead_curves(delivery_from=d, delivery_to=d + timedelta(days=1))
            if not (cv.get("days") or [{}])[0].get("available") or not cv.get("products"):
                print("not available", d); break
            p.write_text(json.dumps(cv, default=str)); print("ok", d, flush=True)
            time.sleep(1.0)
        d += timedelta(days=1)
