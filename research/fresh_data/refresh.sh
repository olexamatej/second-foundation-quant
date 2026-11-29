#!/usr/bin/env bash
# Refresh SF research data from Lufy's VM (sf-vm) into /tmp/sf_r3x. Read-only on the VM's live files; no game API calls.
# Usage: bash research/fresh_data/refresh.sh
set -euo pipefail
echo "refresh.sh is disabled (2026-11-29): sf-vm is off-limits. Use the sf.krejzac.cz mirror, see research/FRESH_DATA.md" >&2; exit 1
REPO=$(cd "$(dirname "$0")/../.." && pwd)
PY="$REPO/.venv/bin/python"
OUT=/tmp/sf_r3x; mkdir -p "$OUT/data" "$OUT/fresh"
VMREPO=/srv/hackathon/apps/second-foundation-quant

# 1) consistent sqlite snapshot of market-index (dashboard API may 500 with "disk I/O error"), then CSV export with repo dashboard code
tar -C "$REPO" -cf - dashboard | ssh sf-vm 'sudo -n mkdir -p /tmp/sfdb && sudo -n chown metju /tmp/sfdb && sudo -n -u metju tar -C /tmp/sfdb -xf -'
ssh sf-vm 'set -e; sudo -n python3 -c "
import sqlite3; s=sqlite3.connect(\"file:/srv/hackathon/apps/market-index/data/live.sqlite3?mode=ro\",uri=True); d=sqlite3.connect(\"/tmp/sfdb/live2.sqlite3\"); s.backup(d); d.close()"
sudo -n mv /tmp/sfdb/live2.sqlite3 /tmp/sfdb/live.sqlite3; sudo -n rm -f /tmp/sfdb/live.sqlite3-shm /tmp/sfdb/live.sqlite3-wal; sudo -n chown -R metju /tmp/sfdb
cd /tmp/sfdb && sudo -n -u metju /srv/hackathon/apps/second-foundation-quant/.venv/bin/python -c "
import sys; sys.path.insert(0,\"/tmp/sfdb/dashboard\")
from pathlib import Path
from round_analysis import analysis, resolve_bounds, _csv
p=Path(\"/tmp/sfdb/live.sqlite3\"); start,stop,b=resolve_bounds(p,{\"round\":[\"r3\"]})
pl=analysis(p,b,start,stop,{\"round\":[\"r3\"],\"format\":[\"csv\"]}); open(\"/tmp/sfdb/r3.csv\",\"w\").write(_csv(pl[\"rows\"])); print(\"r3.csv\",start,stop,len(pl[\"rows\"]))"'
scp -q sf-vm:/tmp/sfdb/r3.csv "$OUT/data/r3.csv"

# 2) live bot logs (VM is the writer since 2027-04-05; local runs/live holds earlier days)
cd "$OUT/fresh"
for f in shat_final:shat_vm v2rb_shat:v2rb_vm pnl:pnl_vm leaderboard:lb_vm; do
  ssh sf-vm "cat $VMREPO/runs/live/${f%%:*}.jsonl" > "${f##*:}.jsonl"
done
cat "$REPO/runs/live/shat_final.jsonl" shat_vm.jsonl > shat_all.jsonl
cat "$REPO/runs/live/v2rb_shat.jsonl" v2rb_vm.jsonl > v2rb_all.jsonl
ssh sf-vm "sudo -n journalctl -u second-foundation-bot --no-pager -o cat" > vm_journal.txt
cat "$REPO/runs/live/bot.out" vm_journal.txt > alllog.txt

# 3) per-day live hour shape from the logs ({} = shape off that day)
"$PY" -I -c "
import re,json
cur=None; out={}
for l in open('$OUT/fresh/alllog.txt',errors='ignore'):
    l=l.strip()
    if l.startswith('hour shape:'):
        s=l[len('hour shape:'):].strip(); cur={} if s=='off' else {int(a):float(b) for a,b in (x.split(':') for x in s.split())}
    m=re.search(r' day=(\d{4}-\d\d-\d\d) orders=',l)
    if m and cur is not None: out[m.group(1)]=cur; cur=None
json.dump(out,open('$OUT/fresh/live_shape.json','w')); ks=sorted(out); print('live_shape',len(out),ks[0],ks[-1])
import pandas as pd; d=pd.read_csv('$OUT/data/r3.csv'); x=d.dropna(subset=['market.spread_eur_mwh'])
print('r3 rows to',d.delivery_utc.max(),'| settled to',x.delivery_utc.max())
r=[json.loads(l) for l in open('$OUT/fresh/shat_all.jsonl')]; print('shat last day',r[-1]['day'],r[-1]['strategy'])
"
date -u +"refreshed %Y-%m-%dT%H:%MZ" | tee "$OUT/fresh/REFRESHED"
