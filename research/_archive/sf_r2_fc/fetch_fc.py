"""GET-only backfill of live forecast runs + outage notices per delivery day -> data/live_forecasts/<day>.json.
Keeps only rows issued at/before the gate (D-1 12:00 UTC); records create_date_utc / published_utc per row.
Usage: python fetch_fc.py 2025-01-01 2026-01-25. Key from env or ~/.config (never printed)."""
import json, os, sys, time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "kit"))
from sf_hackathon_client import GameClient
KEY = os.environ.get("SF_HACKATHON_API_KEY") or Path.home().joinpath(".config/sf-hackathon/api_key").read_text().strip()
OUT = ROOT / "data/live_forecasts"; OUT.mkdir(parents=True, exist_ok=True)
d0, d1 = (date.fromisoformat(x) for x in sys.argv[1:3])
def iso(r): return {k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in r.items()}
with GameClient("https://hackathon.ana.secfo.dev", KEY, timeout=60.0, max_retries=3) as c:
    d = d0
    while d <= d1:
        p = OUT / f"{d}.json"
        if not p.exists():
            gate = datetime(d.year, d.month, d.day, tzinfo=timezone.utc) - timedelta(hours=12)
            fc = c.get_forecasts(delivery_from=d, delivery_to=d + timedelta(days=1))
            if not fc["rows"]:
                print("empty", d); break
            time.sleep(0.25)
            nt = c.get_outage_notices(delivery_from=d - timedelta(days=1), delivery_to=d + timedelta(days=1))
            f_rows = [iso(r) for r in fc["rows"] if r["create_date_utc"] <= gate]
            n_rows = [iso(r) for r in nt["rows"] if r["published_utc"] <= gate]
            p.write_text(json.dumps({"day": str(d), "gate": gate.isoformat(), "forecasts": f_rows, "notices": n_rows,
                                     "dropped_post_gate": [len(fc["rows"]) - len(f_rows), len(nt["rows"]) - len(n_rows)]}))
            print("ok", d, len(f_rows), len(n_rows), flush=True)
            time.sleep(0.25)
        d += timedelta(days=1)
