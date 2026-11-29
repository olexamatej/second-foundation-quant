"""Read-only leaderboard poller (GET api/game/leaderboard only).
Every POLL_S seconds fetch the latest standings; when as_of_round_id changes, append one line to
data/leaderboard_snaps/snaps.jsonl. Stop: kill $(cat data/leaderboard_snaps/poller.pid)."""
import json, os, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "kit"))
from sf_hackathon_client import GameClient
KEY = os.environ.get("SF_HACKATHON_API_KEY") or Path.home().joinpath(".config/sf-hackathon/api_key").read_text().strip()
OUT = ROOT / "data/leaderboard_snaps"; OUT.mkdir(parents=True, exist_ok=True)
POLL_S = float(os.environ.get("POLL_S", "10"))
(OUT / "poller.pid").write_text(str(os.getpid()))
snaps = OUT / "snaps.jsonl"
last = None
if snaps.exists():
    for line in snaps.read_text().splitlines():
        if line.strip(): last = json.loads(line)["as_of_round_id"]
with GameClient("https://hackathon.ana.secfo.dev", KEY, timeout=30.0, max_retries=2) as c:
    while True:
        try:
            lb = c.get_leaderboard(limit=100)
            rid = str(lb.get("as_of_round_id"))
            if rid != last:
                rec = {"polled_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "as_of_round_id": rid,
                       "as_of_simulated_at": str(lb.get("as_of_simulated_at")), "provisional": lb.get("provisional"),
                       "frozen_at": str(lb.get("frozen_at")), "total_teams": lb.get("total_teams"),
                       "teams": {e["team_name"]: e["released_pnl_eur"] for e in lb["entries"]},
                       "team_ids": {e["team_name"]: e["team_id"] for e in lb["entries"]}}
                with snaps.open("a") as f: f.write(json.dumps(rec) + "\n")
                last = rid
                print(rec["polled_at"], rec["as_of_simulated_at"], flush=True)
        except Exception as e:  # keep polling; errors are logged without the key (client redacts)
            print("ERR", type(e).__name__, str(e)[:200], flush=True)
            time.sleep(30)
        time.sleep(POLL_S)
