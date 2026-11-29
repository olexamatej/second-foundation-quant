"""GET-only: round data (outlook/market) 3-day chunks into /tmp/sfrefit/rd_<day>.json from argv[1] to argv[2].
Forecasts use research/sf_r2_fc/fetch_fc.py. Key from env or ~/.config (never printed)."""
import json, os, sys, time
from datetime import date, timedelta
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "kit"))
from sf_hackathon_client import GameClient
KEY = os.environ.get("SF_HACKATHON_API_KEY") or Path.home().joinpath(".config/sf-hackathon/api_key").read_text().strip()
OUT = Path("/tmp/sfrefit")
d, d1 = (date.fromisoformat(x) for x in sys.argv[1:3])
with GameClient("https://hackathon.ana.secfo.dev", KEY, timeout=60.0, max_retries=3) as c:
    while d <= d1:
        r = c.get_round_data(delivery_from=d, delivery_to=d + timedelta(days=3))
        if not r.get("outlook"): print("empty", d); break
        (OUT / f"rd_{d}.json").write_text(json.dumps(r, default=str)); print("ok", d, flush=True)
        time.sleep(0.5); d += timedelta(days=3)
