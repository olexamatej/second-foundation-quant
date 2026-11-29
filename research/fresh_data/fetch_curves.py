import json, os, sys, time
from datetime import date, timedelta
from pathlib import Path
ROOT = Path("/home/dev/projects/personal/second-foundation-quant"); sys.path.insert(0, str(ROOT))
from bot.run import GameClient, URL
key = Path(os.path.expanduser("~/.config/sf-hackathon/api_key")).read_text().strip()
out = ROOT / "data/sf_shadow/curves"
d = date(2027, 4, 5); miss = 0
with GameClient(URL, key, timeout=20.0, max_retries=1, max_retry_delay=2.0) as c:
    while miss < 2:
        p = out / f"curves_{d}.json"
        if not p.exists():
            try:
                cv = c.get_day_ahead_curves(delivery_from=d, delivery_to=d + timedelta(days=1))
                if (cv.get("days") or [{}])[0].get("available") and cv.get("products"):
                    p.write_text(json.dumps(cv, default=str)); miss = 0
                else:
                    miss += 1; print("unavailable", d, flush=True)
            except Exception as e:
                miss += 1; print("err", d, type(e).__name__, str(e)[:100], flush=True)
            time.sleep(2.1)
        d += timedelta(days=1)
print("last tried", d, flush=True)
