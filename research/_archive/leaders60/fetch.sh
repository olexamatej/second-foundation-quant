#!/usr/bin/env bash
# GET-only fetch from the Strategy Lab dashboard (WireGuard). No game API key. Output: research/leaders60/data/ (not committed).
# Re-fetches teams_all, days, every non-complete teams/day and the last 30-day live range on each run.
set -euo pipefail
cd "$(dirname "$0")"; out=data; mkdir -p "$out"; d=http://10.77.42.1/dashboard
curl -fsS -m 60 "$d/api/market/days" -o "$out/days.json"
curl -fsS -m 60 "$d/api/agent/v1/teams?days=all" -o "$out/teams_all.json"
days=$(python3 -c "import json;print(' '.join(json.load(open('$out/days.json'))['live_days']))")
for day in $days; do
  f="$out/teamday_$day.json"
  if [[ -s $f && ${FORCE:-0} != 1 ]] && python3 -c "import json,sys;sys.exit(0 if json.load(open('$f')).get('complete') else 1)"; then continue; fi
  curl -fsS -m 60 "$d/api/teams/day?day=$day" -o "$f" || rm -f "$f"
done
last=$(python3 -c "import json;print(json.load(open('$out/days.json'))['live_days'][-1])")
python3 - "$last" <<'PY' | while read e; do [[ -s $out/range_$e.json && $e != "$last" && ${FORCE:-0} != 1 ]] || curl -fsS -m 120 "$d/api/market/range?source=live&end=$e&days=30" -o "$out/range_$e.json"; done
import sys, datetime as dt
last = dt.date.fromisoformat(sys.argv[1]); e = dt.date(2025, 1, 30)
while e < last: print(e); e += dt.timedelta(days=30)
print(last)
PY
date -u +%FT%TZ > "$out/fetched_at.txt"
curl -fsS -m 60 "$d/api/oracle/parts" -o "$out/oracle_parts.json" || echo "oracle/parts failed" >&2
