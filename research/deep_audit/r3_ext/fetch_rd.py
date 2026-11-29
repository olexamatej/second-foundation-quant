"""GET-only: live round data (outlook, market) in 3-day chunks from 2025-01-01 into /tmp/sfrefit_nh/rd_<day>.json.
Same route as research/sf60_refit/fetch.py; skips files that exist. Usage: fetch_rd.py N_CHUNKS. Key never printed."""
import json, os, sys, time
from datetime import date, timedelta
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "kit"))
from sf_hackathon_client import GameClient
OUT = Path("/tmp/sfrefit_nh")
KEY = os.environ.get("SF_HACKATHON_API_KEY") or Path.home().joinpath(".config/sf-hackathon/api_key").read_text().strip()
with GameClient("https://hackathon.ana.secfo.dev", KEY, timeout=60.0, max_retries=3) as c:
    for i in range(int(sys.argv[1])):
        d = date(2025, 1, 1) + timedelta(days=3 * i)
        p = OUT / f"rd_{d}.json"
        if p.exists():
            continue
        r = c.get_round_data(delivery_from=d, delivery_to=d + timedelta(days=3))
        p.write_text(json.dumps(r, default=str)); print("ok", d, flush=True); time.sleep(1.0)
