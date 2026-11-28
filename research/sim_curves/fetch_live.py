"""GET-only: dashboard weather (forecasters, thermal announced) for live days -> out/live/weather.parquet.
Needs WireGuard. Never touches the game API."""
from __future__ import annotations
import json
import urllib.request
from pathlib import Path
import pandas as pd

DASH = "http://10.77.42.1/dashboard"
OUT = Path(__file__).parent / "out" / "live"


def get(path: str):
    with urllib.request.urlopen(DASH + path, timeout=60) as r:
        return json.load(r)


def main():
    days = get("/api/market/days")["live_days"]
    rows = []
    end = pd.Timestamp(days[-1])
    first = pd.Timestamp(days[0])
    while end >= first:
        w = get(f"/api/weather?source=live&end={end.date()}&days=60")
        for h in w["hours"]:
            r = {"delivery_utc": h["delivery_utc"], "thermal_announced_mw": h["thermal"]["announced"]}
            for tech in ("solar", "wind", "load"):
                for i, v in enumerate(h[tech]["forecasters"], 1):
                    r[f"{tech}_forecaster_{i}"] = v
                r[f"{tech}_da_view"] = h[tech]["da_view"]
            rows.append(r)
        end -= pd.Timedelta(days=60)
    df = pd.DataFrame(rows).drop_duplicates("delivery_utc")
    df["delivery_utc"] = pd.to_datetime(df.delivery_utc, utc=True)
    df = df.set_index("delivery_utc").sort_index()
    df.to_parquet(OUT / "weather.parquet")
    print(len(df), df.index.min(), df.index.max())


if __name__ == "__main__":
    main()
