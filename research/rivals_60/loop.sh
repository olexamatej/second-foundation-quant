#!/usr/bin/env bash
# Re-fetch (GET only) + analyse every ${EVERY:-1200}s until local CET time ${UNTIL} (HHMM, e.g. 0050). Logs to data/log_<HHMM>.txt.
set -uo pipefail
cd "$(dirname "$0")/../.."
until=${1:?HHMM}; every=${EVERY:-1200}
while :; do
  ts=$(TZ=Europe/Prague date +%H%M); log=research/rivals_60/data/log_$ts.txt
  { research/rivals_60/fetch.sh && uv run python -I research/rivals_60/an.py --last 10 2>/dev/null \
      && uv run python -I research/rivals_60/members.py 10 && uv run python -I research/rivals_60/an60.py; } > "$log" 2>&1
  echo "$ts done $(grep -m1 'last day' "$log")"
  now=$(TZ=Europe/Prague date +%H%M); nxt=$(TZ=Europe/Prague date -d "+$every sec" +%H%M)
  # stop if the next run would pass the target (handles the midnight wrap by comparing with 1200 offset)
  n=$(( (10#$nxt + 1200) % 2400 )); u=$(( (10#$until + 1200) % 2400 ))
  [[ $n -ge $u ]] && break
  sleep "$every"
done
