"""READ-ONLY dump of live feeds + brief + round data for diag D (2025-01-24..26). GET calls only, ~12 requests,
0.4 s apart (well under 5 market reads/s). Output: runs/diag_d/*.json

  SF_HACKATHON_API_KEY=... .venv/bin/python research/scripts/diag/dump_feeds.py
"""

import json
import os
import sys
import time
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "kit"))
from sf_hackathon_client import GameClient  # noqa: E402

OUT = ROOT / "runs" / "diag_d"
ROUNDS = {"2025-01-24": "79def3fd-e585-490a-9ea6-6ad3d981678c", "2025-01-25": "bc3f34c9-df80-4be0-b2fb-361f956a9e46",
          "2025-01-26": "cb45c5ff-92a0-42f9-83be-521035f34657"}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with GameClient("https://hackathon.ana.secfo.dev", os.environ["SF_HACKATHON_API_KEY"], timeout=10.0,
                    max_retries=2) as c:
        for day, rid in ROUNDS.items():
            d = date.fromisoformat(day)
            calls = {
                "brief": lambda: c.get_round_brief(rid),
                "forecasts": lambda: c.get_forecasts(delivery_from=d, delivery_to=d + timedelta(days=1)),
                "notices_D": lambda: c.get_outage_notices(delivery_from=d, delivery_to=d + timedelta(days=1)),
                "notices_Dm1": lambda: c.get_outage_notices(delivery_from=d - timedelta(days=1),
                                                            delivery_to=d + timedelta(days=1)),
            }
            for name, fn in calls.items():
                try:
                    (OUT / f"{name}_{day}.json").write_text(json.dumps(fn(), default=str))
                    print("ok", name, day)
                except Exception as exc:  # keep going, report
                    print("FAIL", name, day, type(exc).__name__, exc)
                time.sleep(0.4)
        try:
            rd = c.get_round_data(delivery_from=date(2025, 1, 24), delivery_to=date(2025, 1, 27))
            (OUT / "round_data_2025-01-24.json").write_text(json.dumps(rd, default=str))
            print("ok round_data")
        except Exception as exc:
            print("FAIL round_data", type(exc).__name__, exc)


if __name__ == "__main__":
    main()
