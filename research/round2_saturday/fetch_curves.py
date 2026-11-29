"""Stream released day-ahead curves and final books requested by a pinned replay.

The JSON request list is read from stdin. The caller stores each successful
response in the isolated research directory and keeps the organizer key in
the configured client environment.
"""

from datetime import date, timedelta
import json
import os
import sys
import time

from sf_hackathon_client import GameClient


def main():
    requests = json.load(sys.stdin)
    with GameClient(
        os.environ.get("SF_HACKATHON_API_URL") or "https://hackathon.ana.secfo.dev",
        os.environ["SF_HACKATHON_API_KEY"],
        timeout=20, max_retries=1,
    ) as client:
        for row in requests:
            day = date.fromisoformat(row["day"])
            try:
                curves = client.get_day_ahead_curves(delivery_from=day, delivery_to=day + timedelta(days=1))
                time.sleep(1)
                book = client.get_team_results(row["round"]) if row["fetch_book"] and curves.get("products") else None
            except Exception as exc:
                print(f"{day} {type(exc).__name__} {getattr(exc, 'status_code', '')}", file=sys.stderr, flush=True)
                time.sleep(1)
                continue
            print(json.dumps({**row, "curves": curves, "book": book}, default=str), flush=True)
            if book is not None:
                time.sleep(1)


if __name__ == "__main__":
    main()
