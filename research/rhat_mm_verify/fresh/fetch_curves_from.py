"""One-off read-only curve download (coordinator-approved 2026-11-29): GET day-ahead-curves from START until 2 misses.
Same as research/fresh_data/fetch_curves.py, but: start date argument, no client retries, hard stop on any 429.
Skips days already on disk; >= 2.1 s between requests; no orders."""
import json, os, sys, time
from datetime import date, timedelta
from pathlib import Path
ROOT = Path("/home/dev/projects/personal/second-foundation-quant"); sys.path.insert(0, str(ROOT))
from bot.run import GameClient, URL
key = Path(os.path.expanduser("~/.config/sf-hackathon/api_key")).read_text().strip()
out = ROOT / "data/sf_shadow/curves"
d = date.fromisoformat(sys.argv[1]); miss = 0; n = 0
with GameClient(URL, key, timeout=20.0, max_retries=0, max_retry_delay=2.0) as c:
    while miss < 2:
        p = out / f"curves_{d}.json"
        if not p.exists():
            try:
                cv = c.get_day_ahead_curves(delivery_from=d, delivery_to=d + timedelta(days=1)); n += 1
                if (cv.get("days") or [{}])[0].get("available") and cv.get("products"):
                    p.write_text(json.dumps(cv, default=str)); miss = 0
                else:
                    miss += 1; print("unavailable", d, flush=True)
            except Exception as e:
                if getattr(e, "status_code", None) == 429 or "429" in str(e):
                    print("STOP 429 at", d, str(e)[:200], flush=True); break
                miss += 1; print("err", d, type(e).__name__, str(e)[:100], flush=True)
            time.sleep(2.1)
        d += timedelta(days=1)
print("requests", n, "last tried", d, flush=True)
