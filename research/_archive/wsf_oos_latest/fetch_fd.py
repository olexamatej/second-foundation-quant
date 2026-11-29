"""GET-only: per live delivery day D, the same feed reads the bot does at gate (bot/run.fetch_feeds):
forecasts [D, D+1), outage notices [D-1, D+1) -> /tmp/sfrefit2/feeds_<D>.json. Usage: fetch_feeds.py 2025-01-01 2025-10-05"""
import json, os, sys, time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "kit"))
from sf_hackathon_client import GameClient
OUT = Path("/tmp/wsf/cache/fd"); OUT.mkdir(exist_ok=True)
KEY = os.environ.get("SF_HACKATHON_API_KEY") or Path.home().joinpath(".config/sf-hackathon/api_key").read_text().strip()
URL = os.environ.get("SF_HACKATHON_API_URL", "https://hackathon.ana.secfo.dev")
def job(d):
    p = OUT / f"feeds_{d}.json"
    if p.exists(): return
    for k in range(20):
        try:
            with GameClient(URL, KEY, timeout=60.0, max_retries=3) as c:
                fc = c.get_forecasts(delivery_from=d, delivery_to=d + timedelta(days=1))["rows"]
                nt = c.get_outage_notices(delivery_from=d - timedelta(days=1), delivery_to=d + timedelta(days=1))["rows"]
            break
        except Exception as e:
            if "429" not in str(e): raise
            time.sleep(2 + k)
    p.write_text(json.dumps({"fc": fc, "nt": nt}, default=str))
a, b = (date.fromisoformat(x) for x in sys.argv[1:3])
days = [a + timedelta(days=i) for i in range((b - a).days)]
with ThreadPoolExecutor(3) as ex:
    list(ex.map(job, days))
print("done", len(list(OUT.glob("feeds_*.json"))))
