"""Parallel GET-only catch-up fetch from the dashboard (team-days + 30-day market/weather windows). Atomic writes.
  uv run python -I research/crowd_mech/fetch_par.py"""
import datetime as dt
import json
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

D = Path(__file__).resolve().parent / "data"
B = "http://10.77.42.1/dashboard"


def get(url: str, out: Path) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=180) as r:
            body = r.read()
        json.loads(body)
        tmp = out.with_suffix(".part")
        tmp.write_bytes(body)
        tmp.replace(out)
        return True
    except Exception as e:  # noqa: BLE001
        print("fail", url, e)
        return False


days = json.loads((D / "days.json").read_text())["live_days"]
jobs = [(f"{B}/api/teams/day?day={d}", D / f"teamday_{d}.json") for d in days if not (D / f"teamday_{d}.json").exists()]
last = dt.date.fromisoformat(days[-1])
e = dt.date(2025, 7, 6)
while e < last:
    e = min(e + dt.timedelta(days=30), last)
    jobs += [(f"{B}/api/market/range?source=live&end={e}&days=30", D / f"mkt_{e}.json"),
             (f"{B}/api/weather?source=live&end={e}&days=30", D / f"wx_{e}.json")]
with ThreadPoolExecutor(12) as ex:
    ok = list(ex.map(lambda j: get(*j), jobs))
print(f"{sum(ok)}/{len(ok)} fetched")
