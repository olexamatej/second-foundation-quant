"""GET-only: fetch released live DA curves for days missing on disk (data/orders_decode/curves/), via the kit client.
Same call and file format as research/orders_decode/fetch.py, without the dashboard day list (VM is down).
Usage: SF_HACKATHON_API_KEY=... .venv/bin/python -I research/sf_crowd_fade/fetch_curves.py FROM TO"""
import json, os, sys, time
from datetime import date, timedelta
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "kit"))
from sf_hackathon_client import GameClient  # noqa: E402
OUT = ROOT / "data/orders_decode/curves"
d0, d1 = date.fromisoformat(sys.argv[1]), date.fromisoformat(sys.argv[2])
with GameClient(os.environ.get("SF_HACKATHON_API_URL", "https://hackathon.ana.secfo.dev"), os.environ["SF_HACKATHON_API_KEY"], timeout=30.0, max_retries=3) as c:
    d = d0
    while d <= d1:
        p = OUT / f"curves_{d}.json"
        if p.exists():
            print("have", d); d += timedelta(days=1); continue
        cv = c.get_day_ahead_curves(delivery_from=d, delivery_to=d + timedelta(days=1))
        if not (cv.get("days") or [{}])[0].get("available") or not cv.get("products"):
            print("not available", d, (cv.get("days") or [{}])[0]); break
        p.write_text(json.dumps(cv, default=str)); print("curves", d, len(cv["products"])); time.sleep(0.3)
        d += timedelta(days=1)
