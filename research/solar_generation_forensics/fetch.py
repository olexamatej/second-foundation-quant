"""Download the dated public releases and ERA5 inputs used by analyze.py."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path
import subprocess
from urllib.parse import urlencode

MARKET = "https://sf.krejzac.cz/api/weather"
ERA5 = "https://archive-api.open-meteo.com/v1/archive"

# Coordinate order matches the site labels in analyze.py.
SITES = {
    "": ((50.08, 51.5, 48.2, 52.52, 48.8, 47.5, 53.55, 52.23, 50.06, 51.23, 52.1, 46.8),
         (14.44, 10.0, 16.37, 13.4, 9.2, 19.0, 10.0, 21.01, 19.94, 6.77, 5.12, 8.3)),
    "west-": ((51.0, 51.5, 52.5, 53.5, 54.5, 53.0, 48.86, 48.1, 49.5, 50.6, 47.2, 45.8, 44.8, 46.6, 50.85, 49.6),
              (-3.0, -0.1, -1.9, -0.5, -2.7, -7.0, 2.35, -1.7, 0.1, 3.05, -1.55, 4.8, -0.55, 0.3, 4.35, 6.13)),
}


def files(cache):
    cohort = cache / "sf-solar-cohort"
    cohort.mkdir(parents=True, exist_ok=True)
    for source, first, last in [("archive", "2023-01-01", "2024-12-31"), ("live", "2025-01-01", "2026-06-24")]:
        start = date.fromisoformat(first)
        stop = date.fromisoformat(last)
        while start <= stop:
            end = min(start + timedelta(days=59), stop)
            query = urlencode(dict(source=source, end=end, days=(end - start).days + 1))
            yield f"{MARKET}?{query}", cohort / f"{source}-{end}.json"
            start = end + timedelta(days=1)
    for region, (lat, lon) in SITES.items():
        for period, start, end in [("archive", "2023-01-01", "2025-01-01"), ("full", "2025-01-01", "2026-06-25")]:
            query = urlencode(dict(latitude=",".join(map(str, lat)), longitude=",".join(map(str, lon)),
                                   start_date=start, end_date=end, hourly="shortwave_radiation",
                                   models="era5", timezone="GMT"))
            yield f"{ERA5}?{query}", cache / f"sf-solar-era5-{region}{period}.json"


def download(job):
    url, output = job
    if output.exists():
        return
    part = output.with_suffix(".part")
    subprocess.run(["curl", "-fsS", "--retry", "2", "--max-time", "90", url, "-o", str(part)], check=True)
    part.replace(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=Path("/tmp"))
    args = parser.parse_args()
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(download, files(args.cache)))
