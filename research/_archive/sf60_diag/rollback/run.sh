#!/usr/bin/env bash
# Read-only scp of the live logs, then history (180 MW, 3 K) and live re-clear for candidates A/B/R/N.
set -euo pipefail
cd "$(dirname "$0")/../../.."
export SF_SNAP="${SF_SNAP:-/tmp/sfx/rollback}"
mkdir -p "$SF_SNAP/fuel_archive"
if [ "${SKIP_SCP:-0}" != 1 ]; then
  for f in pnl.jsonl bot.jsonl fuel_anchor.json v2rd_dhat.jsonl; do
    scp -q "sf-vm:/srv/hackathon/apps/second-foundation-quant/runs/live/$f" "$SF_SNAP/"
  done
  cp /tmp/sfx/shadow/fuel_archive/*.json "$SF_SNAP/fuel_archive/" 2>/dev/null || true
  cp "$SF_SNAP/fuel_anchor.json" "$SF_SNAP/fuel_archive/fuel_anchor_$(date -u +%Y%m%dT%H%M%S).json"
fi
.venv/bin/python -I research/sf60_diag/rollback/hist180.py --procs "${PROCS:-8}"
.venv/bin/python -I research/sf60_diag/rollback/live.py
