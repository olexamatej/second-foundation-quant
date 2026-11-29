"""GET-only backfill for sf_r8_sb, spaced >= 1.1 s: round data (3-day chunks, same grid as sf_r5_nh, from 2026-04-26)
into /tmp/sf_r8/rd and gate-filtered forecasts+notices per day into /tmp/sf_r8/fc. Key never printed.
Usage: fetch.py 2026-04-24 2026-07-20"""
import json, os, sys, time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "kit"))
from sf_hackathon_client import GameClient
KEY = os.environ.get("SF_HACKATHON_API_KEY") or Path.home().joinpath(".config/sf-hackathon/api_key").read_text().strip()
RD, FC = Path("/tmp/sf_r8/rd"), Path("/tmp/sf_r8/fc")
d0, d1 = (date.fromisoformat(x) for x in sys.argv[1:3])
SP = 1.1
def iso(r): return {k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in r.items()}
with GameClient("https://hackathon.ana.secfo.dev", KEY, timeout=60.0, max_retries=3) as c:
    d = date(2025, 1, 1)
    while d <= d1:
        if d >= d0 - timedelta(days=3):
            p = RD / f"rd_{d}.json"
            if not p.exists():
                r = c.get_round_data(delivery_from=d, delivery_to=d + timedelta(days=3))
                p.write_text(json.dumps(r, default=str)); print("rd", d, flush=True); time.sleep(SP)
        d += timedelta(days=3)
    d = d0
    while d <= d1:
        p = FC / f"{d}.json"
        if not p.exists():
            gate = datetime(d.year, d.month, d.day, tzinfo=timezone.utc) - timedelta(hours=12)
            fc = c.get_forecasts(delivery_from=d, delivery_to=d + timedelta(days=1)); time.sleep(SP)
            nt = c.get_outage_notices(delivery_from=d - timedelta(days=1), delivery_to=d + timedelta(days=1)); time.sleep(SP)
            f_rows = [iso(r) for r in fc["rows"] if r["create_date_utc"] <= gate]
            n_rows = [iso(r) for r in nt["rows"] if r["published_utc"] <= gate]
            p.write_text(json.dumps({"day": str(d), "gate": gate.isoformat(), "forecasts": f_rows, "notices": n_rows}))
            print("fc", d, len(f_rows), len(n_rows), flush=True)
        d += timedelta(days=1)
