#!/usr/bin/env bash
# GET-only fetch from the failover dashboard into $IMPACT180_CACHE (default: a temp dir). Not committed.
set -euo pipefail
C=${IMPACT180_CACHE:-$(mktemp -d)}; mkdir -p "$C/ana"; echo "$C"
curl -fsS "https://sf.krejzac.cz/api/agent/v1/teams?days=all" -o "$C/teams_all.json"
for d in $(python3 -c "import json,sys;print(' '.join(json.load(open(sys.argv[1]))['available_days']))" "$C/teams_all.json"); do
  [ -s "$C/ana/$d.json" ] || curl -fsS "https://sf.krejzac.cz/api/market/analysis?day=$d" -o "$C/ana/$d.json"
done
