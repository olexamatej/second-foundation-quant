#!/usr/bin/env bash
# Read-only export of gate-known briefs (outlook + gate + constraints) from the VM sqlite snapshot
# (/tmp/sfdb/live.sqlite3, made by research/fresh_data/refresh.sh). No game API calls.
set -euo pipefail
OUT=${1:-/tmp/sf_dh_fresh/briefs.jsonl}
ssh sf-vm 'python3 - <<PY
import sqlite3, json
c = sqlite3.connect("file:/tmp/sfdb/live.sqlite3?mode=ro", uri=True)
for day, gate, pj in c.execute("select delivery_day, gate_utc, payload_json from briefs where delivery_day >= \"2026-10-20\" order by delivery_day, id"):
    b = json.loads(pj)
    print(json.dumps({"day": day, "gate": gate, "simulated_gate_at": b.get("simulated_gate_at"), "products": b["products"],
                      "order_constraints": b["order_constraints"], "outlook": b["outlook"]}))
PY' > "$OUT"
wc -l "$OUT"
