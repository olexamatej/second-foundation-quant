#!/bin/bash
# GET-only refresh + reanalysis every 5 min until $1 (UTC HH:MM). Output: cache/loop.log
cd "$(dirname "$0")/../../.."
export SF_HACKATHON_API_KEY="$(cat /home/dev/.t3/userdata/secrets/files/c034e9e496b4b984686e4c27e55472f3)"
until [[ "$(date -u +%H:%M)" > "$1" ]]; do
  timeout 280 .venv/bin/python research/scripts/live_impact/fetch.py > /dev/null 2>&1
  { date -u; .venv/bin/python research/scripts/live_impact/analyze.py 2>&1 | grep -A3 -E "n hours|resid ~ team_net|AR\(1\)|day FE|limit flow"; } >> research/scripts/live_impact/cache/loop.log
  sleep 240
done
