"""GET-only backfill of gate feeds (forecasts + outage notices) for the 2025 season into /tmp/sfrefit2, same format as
research/sf_shadow/run.py extend_caches. Uses sf_shadow's polite client (≥ 2 s apart, seconds 12–26 of each 30 s slot,
backoff on 429, no retries); spacing raised to 3 s. Skips files that exist.

  .venv/bin/python research/sf_mayjun/fetch25.py 2025-03-01 2025-09-01
"""
import json, sys
from datetime import date, timedelta
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sf_shadow"))
import run as sh  # noqa: E402

a, b = (date.fromisoformat(x) for x in sys.argv[1:3])
api = sh.Api(); api.SPACING = 3.0
d = a
while d < b:
    p = sh.FD / f"feeds_{d}.json"
    if not p.exists():
        fc = api(lambda c: c.get_forecasts(delivery_from=d, delivery_to=d + timedelta(days=1))["rows"])  # one GET per slot
        nt = api(lambda c: c.get_outage_notices(delivery_from=d - timedelta(days=1), delivery_to=d + timedelta(days=1))["rows"])
        r = {"fc": fc, "nt": nt}
        p.write_text(json.dumps(r, default=str))
        sh.log("feeds", d, len(r["fc"]), "calls", api.calls)
    d += timedelta(days=1)
sh.log("done", api.calls)
