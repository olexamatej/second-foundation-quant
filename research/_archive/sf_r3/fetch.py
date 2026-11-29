"""GET-only cache extension: round data 3-day chunks (/tmp/sfrefit/rd_<d>.json, refetched while any hour is not yet
realised) and gate feeds (/tmp/sfrefit2/feeds_<D>.json via sf60_refit2/fetch_feeds.job). Usage: fetch.py [END]"""
import json, os, sys, time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "kit"))
from sf_hackathon_client import GameClient

def key():
    k = os.environ.get("SF_HACKATHON_API_KEY")
    if k: return k
    for p in (Path.home() / ".config/sf-hackathon/api_key",):
        if p.exists(): return p.read_text().strip()
URL = os.environ.get("SF_HACKATHON_API_URL", "https://hackathon.ana.secfo.dev")
KEY = key()
RD, FD = Path("/tmp/sfrefit"), Path("/tmp/sfrefit2")

def call(fn):
    for k in range(30):
        try:
            with GameClient(URL, KEY, timeout=60.0, max_retries=3) as c:
                return fn(c)
        except Exception as e:
            if "429" not in str(e): raise
            time.sleep(2 + k)

def rd_job(d):
    p = RD / f"rd_{d}.json"
    if p.exists():
        m = json.loads(p.read_text())["market"]
        if m and all(r.get("realised_available") for r in m) and len(m) >= 72: return
    r = call(lambda c: c.get_round_data(delivery_from=d, delivery_to=d + timedelta(days=3)))
    p.write_text(json.dumps(r, default=str))

def fd_job(d):
    p = FD / f"feeds_{d}.json"
    if p.exists(): return
    r = call(lambda c: {"fc": c.get_forecasts(delivery_from=d, delivery_to=d + timedelta(days=1))["rows"],
                        "nt": c.get_outage_notices(delivery_from=d - timedelta(days=1), delivery_to=d + timedelta(days=1))["rows"]})
    p.write_text(json.dumps(r, default=str))

st = call(lambda c: c.get_game_status())
print("status", {k: v for k, v in st.items() if "time" in k or "sim" in k or "round" in k or "date" in k})
end = date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else date.today()
print("end", end, flush=True)
rdd = [date(2025, 1, 1) + timedelta(days=3 * i) for i in range(400) if date(2025, 1, 1) + timedelta(days=3 * i) <= end]
rdd = [d for d in rdd if d >= date(2025, 8, 20)]
fdd = [date(2025, 9, 1) + timedelta(days=i) for i in range((end - date(2025, 9, 1)).days + 2)]
with ThreadPoolExecutor(3) as ex:
    list(ex.map(rd_job, rdd)); list(ex.map(fd_job, fdd))
print("rd", len(list(RD.glob("rd_*.json"))), "feeds", len(list(FD.glob("feeds_*.json"))))
