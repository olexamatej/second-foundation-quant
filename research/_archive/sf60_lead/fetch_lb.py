"""GET-only: per-day leaderboard snapshots (reference_round_id = each delivery day's source round) -> data/sf60_lead/lb.json.
Round ids come from cached /tmp/sfrefit/rd_*.json (sf60_refit/fetch.py). Daily team PnL = diff of consecutive cumulative snapshots."""
import json, os, sys, glob, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "kit"))
from sf_hackathon_client import GameClient
KEY = os.environ.get("SF_HACKATHON_API_KEY") or Path.home().joinpath(".config/sf-hackathon/api_key").read_text().strip()
OUT = ROOT / "data/sf60_lead"; OUT.mkdir(parents=True, exist_ok=True)
rid = {}
for f in glob.glob("/tmp/sfrefit/rd_*.json"):
    for d in json.load(open(f))["days"]:
        if d.get("source_round_id") and d.get("complete"): rid[d["delivery_day"]] = d["source_round_id"]
p = OUT / "lb.json"; lb = json.loads(p.read_text()) if p.exists() else {}
days = sorted(d for d in rid if d >= sys.argv[1])
with GameClient("https://hackathon.ana.secfo.dev", KEY, timeout=60.0, max_retries=3) as c:
    for d in days:
        if d in lb: continue
        r = c.get_leaderboard(limit=100, reference_round_id=rid[d])
        lb[d] = {"as_of": str(r.get("as_of_simulated_at")), "teams": {e["team_name"]: e["released_pnl_eur"] for e in r["entries"]}}
        print(d, lb[d]["as_of"], flush=True); time.sleep(0.1)
p.write_text(json.dumps(lb))
