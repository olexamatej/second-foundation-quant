"""GET-only: r3 hourly analysis rows from the VM dashboard, chunked by month (full window gives disk I/O error)."""
import json, sys, time, urllib.request
from pathlib import Path
import pandas as pd
OUT = Path(__file__).resolve().parent / "cache"; OUT.mkdir(exist_ok=True)
B = "http://10.77.42.1/dashboard/api/agent/v1/rounds/r3/analysis?start={}&end={}"
start, end = pd.Timestamp("2026-11-23"), pd.Timestamp(sys.argv[1] if len(sys.argv) > 1 else "2027-06-30")
m = start
while m <= end:
    e = min(m + pd.offsets.MonthEnd(0), end)
    f = OUT / f"r3_{m:%Y-%m}.json"
    for i in range(4):
        try:
            with urllib.request.urlopen(B.format(m.date(), e.date()), timeout=300) as r:
                d = json.loads(r.read()); break
        except Exception as ex:
            print("retry", m.date(), ex); time.sleep(3 * (i + 1))
    else:
        raise RuntimeError(m)
    f.write_text(json.dumps(d["rows"])); print(m.date(), e.date(), len(d["rows"]))
    m = e + pd.Timedelta(days=1)
