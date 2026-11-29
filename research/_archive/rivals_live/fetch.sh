#!/usr/bin/env bash
# GET-only fetch from the Strategy Lab dashboard (WireGuard). No game API key, no quota.
set -euo pipefail
out=research/rivals_live/data; mkdir -p "$out"; d=http://10.77.42.1/dashboard
curl -fsS -m 60 "$d/api/agent/v1/teams?days=all" -o "$out/teams_all.json"
for e in 2025-01-30 2025-03-01 2025-03-31 2025-04-30 "${1:-2025-05-18}"; do
  curl -fsS -m 120 "$d/api/market/range?source=live&end=$e&days=30" -o "$out/range_$e.json"
done
