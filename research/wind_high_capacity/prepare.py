"""Assemble the spot-checked opening cohort and gate-only forecast features."""
import argparse
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

from research.wind_revision_daily.coverage import capture
from research.wind_revision_value.prepare import fixture

START = date(2026, 2, 10)
STOP = date(2026, 4, 25)


def main(train_file, output):
    if hashlib.sha256(train_file.read_bytes()).hexdigest() != "72a51da086fa46368f5a4663b7aba2d2fe1275c0151bb14c8a47fdcd64d3a3a5":
        raise ValueError("Training input differs from the earlier freeze")
    train = json.loads(train_file.read_bytes())
    days = [START + timedelta(days=i) for i in range((STOP-START).days)]
    with ThreadPoolExecutor(max_workers=4) as pool:
        test = [row for match in pool.map(capture, days) for row in match]
    cache = Path("research/scripts/live_impact/cache_feeds")
    feeds = {row[0]:train["days"][row[0]] for row in train["cohort"]["train"]}
    for row in test:
        feeds.update(json.loads(fixture(cache, date.fromisoformat(row[0]), 1)))
    payload = {"train":train["cohort"]["train"], "test":test, "feeds":feeds}
    output.write_text(json.dumps(payload,separators=(",",":"),allow_nan=False))
    print(len(payload["train"]),len(test),hashlib.sha256(output.read_bytes()).hexdigest())


def merge_panels(fresh_file, early_file, winter_file, winter_cohort, output):
    fresh, early, winter, keys = [json.loads(p.read_bytes()) for p in
                                   (fresh_file, early_file, winter_file, winter_cohort)]
    early_keys = early["cohort"]["test"]
    feeds = fresh["feeds"] | {r[0]:early["days"][r[0]] for r in early_keys} | {r[0]:winter[r[0]] for r in keys}
    combined = dict(train=fresh["train"],test=early_keys+keys+fresh["test"],feeds=feeds)
    output.write_text(json.dumps(combined,separators=(",",":"),allow_nan=False))
    print(hashlib.sha256(output.read_bytes()).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("early",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--merge",nargs=3,type=Path,metavar=("FRESH","WINTER","WINTER_COHORT"))
    args = parser.parse_args()
    if args.merge:
        fresh, winter, keys = args.merge
        merge_panels(fresh,args.early,winter,keys,args.output)
    else:
        main(args.early,args.output)
