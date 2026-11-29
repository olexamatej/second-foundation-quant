"""GET-only: live round data (outlook, market, realised) 2025-01-01.. into /tmp/sfrefit/rd_<day>.json (3-day chunks)."""
import json, os, sys, time
from datetime import date, timedelta
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "kit"))
from sf_hackathon_client import GameClient
OUT = Path("/tmp/wsf/cache/rd")
KEY = os.environ.get("SF_HACKATHON_API_KEY") or Path.home().joinpath(".config/sf-hackathon/api_key").read_text().strip()
URL = os.environ.get("SF_HACKATHON_API_URL", "https://hackathon.ana.secfo.dev")
def job(d):
    p = OUT / f"rd_{d}.json"
    if p.exists(): return
    with GameClient(URL, KEY, timeout=30.0, max_retries=3) as c:
        r = c.get_round_data(delivery_from=d, delivery_to=d + timedelta(days=3))
    p.write_text(json.dumps(r, default=str))
days = [date(2025, 1, 1) + timedelta(days=3 * i) for i in range(int(sys.argv[1]))]
with ThreadPoolExecutor(4) as ex:
    list(ex.map(job, days))
print("done", len(list(OUT.glob("rd_*.json"))))
