"""GET-only fetch of released DA curves for the July hold-out into data/sf_mayjun/curves (sf_shadow format), with
sf_shadow's polite client (≥ 3 s apart, seconds 12–26 of each 30 s slot, backoff on 429). Skips cached days.

  .venv/bin/python research/sf_mayjun/fetchjul.py 2026-06-22 2026-07-21
"""
import json, sys
from datetime import date, timedelta
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "research/sf_shadow"))
import run as sh  # noqa: E402

OUT = ROOT / "data/sf_mayjun/curves"
OUT.mkdir(parents=True, exist_ok=True)
a, b = (date.fromisoformat(x) for x in sys.argv[1:3])
api = sh.Api(); api.SPACING = 3.0
d = a
while d < b:
    p = OUT / f"curves_{d}.json"
    if not p.exists() and not (ROOT / f"data/sf_shadow/curves/curves_{d}.json").exists():
        cv = api(lambda c: c.get_day_ahead_curves(delivery_from=d, delivery_to=d + timedelta(days=1)))
        ok = (cv.get("days") or [{}])[0].get("available") and cv.get("products")
        if ok:
            p.write_text(json.dumps(cv, default=str))
        sh.log("curves", d, "ok" if ok else "unavailable", "calls", api.calls)
    d += timedelta(days=1)
sh.log("done", api.calls)
