"""GET-only: VM rounds/r3/analysis JSON by month -> data/opp180_meow/r3_<YYYY-MM>.json (full window gives disk I/O error)."""
import json, sys, time, urllib.request
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data/opp180_meow"; OUT.mkdir(parents=True, exist_ok=True)
B = "http://10.77.42.1/dashboard/api/agent/v1/rounds/r3/analysis"
months = [("2026-11-23", "2026-11-30")] + [(f"{y}-{m:02d}-01", None) for y, m in
          [(2026, 12)] + [(2027, k) for k in range(1, 8)]]
import calendar
for s, e in months:
    y, m = int(s[:4]), int(s[5:7])
    e = e or f"{y}-{m:02d}-{calendar.monthrange(y, m)[1]:02d}"
    f = OUT / f"r3_{s[:7]}.json"
    for i in range(4):
        try:
            with urllib.request.urlopen(f"{B}?start={s}&end={e}", timeout=180) as r:
                j = json.loads(r.read()); break
        except Exception as ex:
            print("retry", s, ex); time.sleep(3 * (i + 1)); j = None
    if j is None: continue
    f.write_text(json.dumps(j)); print(s, e, len(j.get("rows", [])), j["rows"][-1]["delivery_utc"] if j.get("rows") else None)
