"""Pin non-void settled rounds with 24-hour opening outlooks using public read endpoints."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
import hashlib
import json
from pathlib import Path
import sys
from urllib.request import Request, urlopen

START = date(2025, 11, 24)
STOP = date(2026, 2, 10)
GAME = "652d07ba-9d1d-4f63-80e6-b2dd3c6cd9de"


def get(path):
    with urlopen(Request("https://sf.krejzac.cz/"+path, headers={"User-Agent":"sf-wind-coverage/1"}),timeout=15) as resp:
        return json.load(resp)


def capture(day):
    eligible = []
    for item in get("api/agent/v1/rounds?day="+str(day))["rounds"]:
        rec = get(item["path"])
        release, brief = rec.get("release") or {}, rec.get("brief") or {}
        if (rec["game_id"]==GAME and rec["active_game"] and rec["current_release"] and release.get("complete")
                and release.get("available") and not release.get("voided_by") and len(brief.get("outlook",[]))==24):
            eligible.append([str(day),rec["round_id"],rec["history_revision"],release["data_version"]])
    if len(eligible)>1:
        raise ValueError(f"Multiple eligible rounds on {day}")
    return eligible


if __name__=="__main__":
    days=[START+timedelta(days=i) for i in range((STOP-START).days)]
    with ThreadPoolExecutor(max_workers=4) as pool:
        rows=[r for result in pool.map(capture,days) for r in result]
    raw=json.dumps(rows,separators=(",",":")).encode()
    Path(sys.argv[1]).write_bytes(raw)
    print("Matched",len(rows),"of",len(days),"digest",hashlib.sha256(raw).hexdigest())
    print("By month",{m:sum(r[0].startswith(m) for r in rows) for m in sorted({d.isoformat()[:7] for d in days})})
