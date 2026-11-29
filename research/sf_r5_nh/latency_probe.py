"""GET-only latency probe: which curve day is released while the latest round is open? Prints game status day and default curve day."""
import json, os, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "kit"))
from sf_hackathon_client import GameClient
KEY = os.environ.get("SF_HACKATHON_API_KEY") or Path.home().joinpath(".config/sf-hackathon/api_key").read_text().strip()
with GameClient("https://hackathon.ana.secfo.dev", KEY, timeout=60.0, max_retries=3) as c:
    st = c.get_game_status()
    cv = c.get_day_ahead_curves()
def strip(o, depth=0):
    if isinstance(o, dict): return {k: strip(v, depth+1) for k, v in o.items() if k not in ("products",)}
    if isinstance(o, list): return [strip(x, depth+1) for x in o[:3]]
    return o
print(json.dumps(strip(st), default=str)[:1500]); print(json.dumps(strip(cv), default=str)[:800])
