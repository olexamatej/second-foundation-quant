#!/bin/bash
# GET-only, throttled to 1 req/s so the live bot is not starved. Extends re-clear inputs to the latest settled day.
set -x
cd /home/dev/projects/personal/second-foundation-quant
P=.venv/bin/python
$P -I research/deep_audit/r3_ext/fetch_curves.py 2026-06-07
$P -I research/deep_audit/r3_ext/fetch_rd.py 202
$P -I research/deep_audit/r3_ext/fetch_fc.py 2026-04-24 2026-08-25
echo DONE
