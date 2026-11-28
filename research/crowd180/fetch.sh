#!/usr/bin/env bash
# GET-only fetch from the Strategy Lab dashboard (WireGuard). No game API key. Output: research/crowd180/data/ (not committed).
set -euo pipefail
cd "$(dirname "$0")"; out=data; mkdir -p "$out"; d=http://10.77.42.1/dashboard
curl -fsS -m 60 "$d/api/market/days" -o "$out/days.json"
curl -fsS -m 60 "$d/api/agent/v1/teams?days=all" -o "$out/teams_all.json"
days=$(python3 -c "import json;print(' '.join(json.load(open('$out/days.json'))['live_days']))")
for day in $days; do
  f="$out/teamday_$day.json"
  if [[ -s $f ]] && python3 -c "import json,sys;sys.exit(0 if json.load(open('$f')).get('complete') else 1)"; then continue; fi
  curl -fsS -m 60 "$d/api/teams/day?day=$day" -o "$f" || rm -f "$f"
done
last=$(python3 -c "import json;print(json.load(open('$out/days.json'))['live_days'][-1])")
python3 - "$last" <<'PY' | while read e; do [[ -s data/range_$e.json && $e != "$last" ]] || curl -fsS -m 120 "$d/api/market/range?source=live&end=$e&days=30" -o "data/range_$e.json"; done
import sys, datetime as dt
last = dt.date.fromisoformat(sys.argv[1]); e = dt.date(2025, 1, 30)
while e < last: print(e); e += dt.timedelta(days=30)
print(last)
PY
