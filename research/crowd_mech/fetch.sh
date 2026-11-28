#!/usr/bin/env bash
# GET-only fetch from the Strategy Lab dashboard (WireGuard, no game key). Output: research/crowd_mech/data/ (gitignored).
# Usage: research/crowd_mech/fetch.sh [--archive]   (archive = zero-team 2023-2024 weather, needed once)
set -euo pipefail
cd "$(dirname "$0")"; out=data; mkdir -p "$out"; d=http://10.77.42.1/dashboard
curl -fsS -m 60 "$d/api/market/days" -o "$out/days.json"
curl -fsS -m 120 "$d/api/agent/v1/teams?days=all" -o "$out/teams_all.json"
live=$(python3 -c "import json;print(' '.join(json.load(open('$out/days.json'))['live_days']))")
last=${live##* }
for day in $live; do
  f="$out/teamday_$day.json"
  if [[ -s $f ]] && python3 -c "import json,sys;sys.exit(0 if json.load(open('$f')).get('complete') else 1)"; then continue; fi
  curl -fsS -m 60 "$d/api/teams/day?day=$day" -o "$f" || rm -f "$f"
done
# live weather (forecasts + realised fundamentals + spread) and market (DA, realised) in windows ending at `last`
python3 - "$last" <<'PY' > "$out/ends.txt"
import sys, datetime as dt
last = dt.date.fromisoformat(sys.argv[1]); e = dt.date(2025, 1, 30)
while e < last: print(e); e += dt.timedelta(days=30)
print(last)
PY
while read -r e; do
  [[ -s $out/mkt_$e.json && $e != "$last" ]] || curl -fsS -m 180 "$d/api/market/range?source=live&end=$e&days=30" -o "$out/mkt_$e.json"
  [[ -s $out/wx_$e.json && $e != "$last" ]] || curl -fsS -m 180 "$d/api/weather?source=live&end=$e&days=30" -o "$out/wx_$e.json"
done < "$out/ends.txt"
if [[ ${1:-} == --archive ]]; then
  e=2023-01-30
  while [[ $e < 2025-01-01 ]]; do
    [[ -s $out/awx_$e.json ]] || curl -fsS -m 180 "$d/api/weather?source=archive&end=$e&days=30" -o "$out/awx_$e.json"
    [[ -s $out/amkt_$e.json ]] || curl -fsS -m 180 "$d/api/market/range?source=archive&end=$e&days=30" -o "$out/amkt_$e.json"
    e=$(date -d "$e + 30 days" +%F)
  done
  curl -fsS -m 180 "$d/api/weather?source=archive&end=2024-12-31&days=30" -o "$out/awx_2024-12-31.json"
  curl -fsS -m 180 "$d/api/market/range?source=archive&end=2024-12-31&days=30" -o "$out/amkt_2024-12-31.json"
fi
echo "last live day $last"
