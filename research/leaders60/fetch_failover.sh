#!/usr/bin/env bash
# GET-only fetch from the failover Strategy Lab (public, read-only).
set -euo pipefail
out=research/leaders60/data; mkdir -p "$out"; d=https://sf.krejzac.cz
curl -fsS -m 120 "$d/api/agent/v1/teams?days=all" -o "$out/teams.json"
for e in 2025-07-31 2025-08-30 2025-09-29 2025-10-29 2025-11-28 2025-12-28 2026-01-27 2026-02-26 2026-03-03; do
  curl -fsS -m 120 "$d/api/market/range?source=live&end=$e&days=30" -o "$out/range_$e.json"
done
