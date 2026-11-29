"""GET-only pull from the Lufy VM API (sole source) -> data/lead180_runaway/{vm_days/*.json, vm_r3_*.csv}.
api/teams/day?day=D  : per-team day PnL/rank/implied MW + 24 hours (DA, realised, spread, components, our net/pnl)
api/agent/v1/rounds/r3/analysis?format=csv by month : hourly gate forecasts per provider, actuals, own results.
Sequential; on 'disk I/O error'/500 retries, then splits month into weeks; failures -> fetch_failures.json."""
import json, sys, time, datetime as dt, urllib.request
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]; OUT = ROOT / "data/lead180_runaway"; DAYS = OUT / "vm_days"; DAYS.mkdir(parents=True, exist_ok=True)
VM = "http://10.77.42.1/dashboard/"
fail = []

def get(url, tries=3):
    for i in range(tries):
        try:
            with urllib.request.urlopen(url, timeout=120) as r:
                b = r.read()
            if b"disk I/O error" in b[:200]:
                raise RuntimeError("disk I/O error")
            return b
        except Exception as e:
            err = str(e); time.sleep(1 + i)
    fail.append({"url": url, "error": err}); return None

idx = json.loads(get(VM + "api/teams/day"))
avail = [d for d in idx["available_days"] if d >= "2026-11-23"]
for d in avail:
    f = DAYS / f"{d}.json"
    if f.exists() and json.load(open(f)).get("complete"):
        continue
    b = get(VM + f"api/teams/day?day={d}")
    if b: f.write_bytes(b)

def months(a, b):
    s = dt.date.fromisoformat(a)
    while s <= b:
        e = (s.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
        yield s, min(e, b + dt.timedelta(days=1)); s = e
last = dt.date.fromisoformat(avail[-1])
refetch_from = sys.argv[1] if len(sys.argv) > 1 else "2027-06-01"
for s, e in months("2026-11-23", last):
    f = OUT / f"vm_r3_{s}.csv"
    if f.exists() and str(s) < refetch_from:
        continue
    b = get(VM + f"api/agent/v1/rounds/r3/analysis?format=csv&start={s}&stop={e}")
    if b is None:  # split into weekly chunks
        parts, w = [], s
        while w < e:
            we = min(w + dt.timedelta(days=7), e)
            pb = get(VM + f"api/agent/v1/rounds/r3/analysis?format=csv&start={w}&stop={we}")
            if pb: parts.append(pb if not parts else pb.split(b"\n", 1)[1])
            w = we
        b = b"".join(parts) if parts else None
    if b: f.write_bytes(b)
json.dump(fail, open(OUT / "fetch_failures.json", "w"), indent=1)
print("days", len(avail), avail[0], avail[-1], "failures", len(fail))
