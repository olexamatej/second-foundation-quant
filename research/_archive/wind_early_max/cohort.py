"""Pin training and evaluation rounds using the public round index and opening coverage alone."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
import hashlib
import json
from pathlib import Path
import sys

from research.wind_revision_daily.coverage import capture

TRAIN = (date(2025, 4, 1), date(2025, 6, 29))
TEST = (date(2025, 7, 1), date(2025, 8, 29))


def dates(bounds):
    start, stop = bounds
    return [start + timedelta(days=i) for i in range((stop-start).days)]


if __name__ == "__main__":
    output = {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for name, bounds in (("train", TRAIN), ("test", TEST)):
            rows = [row for match in pool.map(capture, dates(bounds)) for row in match]
            output[name] = rows
            print(name, len(rows), "of", len(dates(bounds)), flush=True)
    raw = json.dumps(output, separators=(",", ":")).encode()
    Path(sys.argv[1]).write_bytes(raw)
    print(hashlib.sha256(raw).hexdigest())
