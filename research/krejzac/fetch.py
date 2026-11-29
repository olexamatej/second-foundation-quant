"""GET-only mirror of the round-2 team data on https://sf.krejzac.cz (Strategy Lab dashboard; source = game /screen/data).
Writes data/krejzac/: overview_all.json (all-teams daily+cumulative, corr_with_us...), market_days.json,
days/<day>.json (per-team day PnL, day_rank, implied_avg_mw, style, clusters, 24 hourly spreads + drivers).
Incremental: complete days already on disk are skipped; rerun any time.
  .venv/bin/python research/krejzac/fetch.py
"""
import json, time, urllib.request
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data/krejzac"; (OUT / "days").mkdir(parents=True, exist_ok=True)
B = "https://sf.krejzac.cz/"

def get(p):
    for i in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(B + p, headers={"User-Agent": "sf-mirror"}), timeout=60) as r:
                return json.loads(r.read())
        except Exception as e:
            print("retry", p, type(e).__name__); time.sleep(2 * (i + 1))
    raise RuntimeError(p)

ov = get("api/teams/overview?days=all"); (OUT / "overview_all.json").write_text(json.dumps(ov))
(OUT / "market_days.json").write_text(json.dumps(get("api/market/days")))
n = 0
for day in ov["available_days"]:
    f = OUT / "days" / f"{day}.json"
    if f.exists() and json.loads(f.read_text()).get("complete"): continue
    f.write_text(json.dumps(get(f"api/teams/day?day={day}"))); n += 1; time.sleep(0.05)
print(f"days on disk {len(list((OUT/'days').glob('*.json')))}, fetched {n}, latest {ov['available_days'][-1]}")
