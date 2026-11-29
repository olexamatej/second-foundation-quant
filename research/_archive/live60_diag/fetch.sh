#!/usr/bin/env bash
# GET-only refresh: dashboard (WireGuard, no key) + read-only copy of the VM live logs. Output: research/live60_diag/data/ (not committed).
set -euo pipefail
cd "$(dirname "$0")"; out=data; mkdir -p "$out/vm"; d=http://10.77.42.1/dashboard
for f in bot pnl leaderboard v2rb_shat v2rd_dhat; do
  ssh sf-vm "cat /srv/hackathon/apps/second-foundation-quant/runs/live/$f.jsonl" > "$out/vm/$f.jsonl.tmp" && mv "$out/vm/$f.jsonl.tmp" "$out/vm/$f.jsonl"
done
curl -fsS -m 60 "$d/api/agent/v1/teams?days=all" -o "$out/teams_all.json"
days=$(python3 -c "import json;print(' '.join(x['day'] for x in json.load(open('$out/teams_all.json'))['daily'] if x['cap_mw']>=60 and x['complete']))")
for day in $days; do
  f="$out/teamday_$day.json"
  if [[ -s $f ]] && python3 -c "import json,sys;sys.exit(0 if json.load(open('$f')).get('complete') else 1)"; then continue; fi
  curl -fsS -m 60 "$d/api/teams/day?day=$day" -o "$f" || rm -f "$f"
done
