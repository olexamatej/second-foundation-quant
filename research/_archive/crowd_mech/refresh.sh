#!/usr/bin/env bash
# Wait for the WireGuard dashboard, then GET-fetch it and copy VM live logs read-only (atomic: never truncates on failure).
# Usage: research/crowd_mech/refresh.sh [deadline HH:MM CET, default 02:45]
set -uo pipefail
cd "$(dirname "$0")"
deadline=$(date -d "$(TZ=Europe/Prague date +%F) ${1:-02:45} CET" +%s)
until curl -fsS -m 10 -o /dev/null http://10.77.42.1/dashboard/api/market/days; do
  (( $(date +%s) > deadline )) && { echo "dashboard still down at deadline"; exit 1; }
  sleep 60
done
./fetch.sh 2>&1 | tail -2
for f in pnl v2rd_dhat v2rb_shat; do
  if ssh -o ConnectTimeout=15 sf-vm "cat /srv/hackathon/apps/second-foundation-quant/runs/live/$f.jsonl" > "data/.vm_$f.tmp" && [[ -s data/.vm_$f.tmp ]]; then
    mv "data/.vm_$f.tmp" "data/vm_$f.jsonl"
  else
    rm -f "data/.vm_$f.tmp"; echo "vm copy $f failed"
  fi
done
TZ=Europe/Prague date +"refreshed %H:%M"
