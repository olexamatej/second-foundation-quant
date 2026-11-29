#!/usr/bin/env bash
# One command: copy the live logs read-only from the VM, then run the shadow evaluation.
#   research/shadow_eval/run.sh            (SF_SNAP=/tmp/sfx/shadow by default; SKIP_SCP=1 to reuse the copy)
set -euo pipefail
cd "$(dirname "$0")/../.."
export SF_SNAP="${SF_SNAP:-/tmp/sfx/shadow}"
mkdir -p "$SF_SNAP"
if [ "${SKIP_SCP:-0}" != 1 ]; then
  for f in pnl.jsonl bot.jsonl fuel_anchor.json v2rd_dhat.jsonl; do
    scp -q "sf-vm:/srv/hackathon/apps/second-foundation-quant/runs/live/$f" "$SF_SNAP/"
  done
  mkdir -p "$SF_SNAP/fuel_archive"   # the VM file keeps only 28 days: keep every pull
  cp "$SF_SNAP/fuel_anchor.json" "$SF_SNAP/fuel_archive/fuel_anchor_$(date -u +%Y%m%dT%H%M%S).json"
fi
exec .venv/bin/python research/shadow_eval/evaluate.py
