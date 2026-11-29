"""GET-only refresh of released live day-ahead curves + our pnl.jsonl (read-only scp from sf-vm).

  uv run python -I research/own_impact/fetch.py [--from 2025-05-16]

Reuses research/scripts/live_impact/cache/curves_*.json (never writes there); new days go to
research/own_impact/cache/curves_<day>.json. Never calls any write endpoint; 1 request / 4 s, <= 30 days per run, stops on the first 429.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "kit"))
from sf_hackathon_client import APIError, GameClient  # noqa: E402

CACHE = HERE / "cache"
SHARED = ROOT / "research/scripts/live_impact/cache"
URL = os.environ.get("SF_HACKATHON_API_URL", "https://hackathon.ana.secfo.dev")
KEYFILE = Path("/home/dev/.t3/userdata/secrets/files/c034e9e496b4b984686e4c27e55472f3")
VM = "sf-vm:/srv/hackathon/apps/second-foundation-quant/runs/live/"


def have(d: date) -> bool:
    for c in (CACHE, SHARED):
        f = c / f"curves_{d}.json"
        if f.exists():
            try:
                if json.loads(f.read_text())["days"][0].get("available"):
                    return True
            except (ValueError, KeyError, IndexError):
                pass
    return False


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="start", default="2025-01-01")
    ap.add_argument("--max-days", type=int, default=30)  # per run; live bot shares the rate limit
    a = ap.parse_args()
    CACHE.mkdir(exist_ok=True)
    for f in ("pnl.jsonl", "bot.jsonl"):
        try:
            subprocess.run(["scp", "-q", "-o", "ConnectTimeout=10", VM + f, str(CACHE / f) + ".tmp"], check=True, timeout=60)
            (CACHE / (f + ".tmp")).replace(CACHE / f)
        except (subprocess.SubprocessError, OSError) as exc:
            print(f"scp {f} failed ({type(exc).__name__}), using cached copy")
    key = os.environ.get("SF_HACKATHON_API_KEY") or KEYFILE.read_text().strip()
    days = sorted({json.loads(x)["day"] for x in (CACHE / "pnl.jsonl").read_text().splitlines()})
    last = date.fromisoformat(days[-1])
    d, n = date.fromisoformat(a.start), 0
    with GameClient(URL, key, timeout=20.0, max_retries=0) as c:
        while d <= last and n < a.max_days:
            if not have(d):
                try:
                    cv = c.get_day_ahead_curves(delivery_from=d, delivery_to=d + timedelta(days=1))
                except APIError as exc:
                    if exc.status_code == 429:
                        print("429 -> stop this run (leave headroom for the live bot)")
                        break
                    raise
                dd = cv.get("days") or []
                if dd and dd[0].get("available") and cv.get("products"):
                    (CACHE / f"curves_{d}.json").write_text(json.dumps(cv, default=str))
                    n += 1
                else:
                    print("not available", d)
                time.sleep(4.0)
            d += timedelta(days=1)
        # VM unreachable -> our settled orders straight from the API (round id = curves' source_round_id)
        api = CACHE / "pnl_api.jsonl"
        got = {json.loads(x)["day"] for x in api.read_text().splitlines()} if api.exists() else set()
        m = 0
        for f in sorted(CACHE.glob("curves_*.json")):
            day = f.stem[7:]
            if day <= str(last) or day in got or m >= a.max_days:
                continue
            rid = json.loads(f.read_text())["days"][0]["source_round_id"]
            try:
                tr = c.get_team_results(rid)
            except APIError as exc:
                print(f"team results {day}: {exc.status_code}")
                break
            time.sleep(4.0)
            if not (tr.get("score") or {}).get("pnl_complete"):
                continue
            row = {"round": rid, "day": day, "submitted_utc": None, "voided_by": tr.get("voided_by"), "hours": [
                {"hour": str(o["delivery_utc"])[11:13], "side": o["side"], "price": o["price_eur_mwh"], "mw": o["volume_mw"],
                 "filled": o.get("filled_mw"), "da": o.get("day_ahead_price_eur_mwh"),
                 "realised": o.get("realised_price_eur_mwh"), "pnl": o.get("pnl_eur")} for o in tr.get("orders", [])]}
            with api.open("a") as fh:
                fh.write(json.dumps(row, default=str) + "\n")
            m += 1
        last_curve = max(f.stem[7:] for f in CACHE.glob("curves_*.json"))
        if n == 0 and last_curve < str(date.today()):  # curves beyond the pnl log: walk on from the last curve day
            d = date.fromisoformat(last_curve) + timedelta(days=1)
            while n < a.max_days:
                try:
                    cv = c.get_day_ahead_curves(delivery_from=d, delivery_to=d + timedelta(days=1))
                except APIError as exc:
                    print(f"curves {d}: {exc.status_code}")
                    break
                dd = cv.get("days") or []
                if not (dd and dd[0].get("available") and cv.get("products")):
                    break
                (CACHE / f"curves_{d}.json").write_text(json.dumps(cv, default=str))
                n += 1
                d += timedelta(days=1)
                time.sleep(4.0)
    print(f"fetched {n} new curve days, {m} team-result days via API; VM pnl last day {last}")


if __name__ == "__main__":
    main()
