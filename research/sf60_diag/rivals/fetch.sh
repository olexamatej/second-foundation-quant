#!/usr/bin/env bash
# Read-only: all teams' published daily PnL (WireGuard Strategy Lab API).
set -euo pipefail
cd "$(dirname "$0")"; mkdir -p data
curl -fsS -m 30 'http://10.77.42.1/dashboard/api/agent/v1/teams?days=all' -o data/teams_all.json
