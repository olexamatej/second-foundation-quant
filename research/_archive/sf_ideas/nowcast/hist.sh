#!/usr/bin/env bash
# History gate: research/sizing engine via the rollback harness's sizer (A = v2rs0.0195_20_0.5), rec = nowcast Ŝ.
set -euo pipefail
cd "$(dirname "$0")/../../.."
for k in 0.0087 0.02 0.028; do
  .venv/bin/python -I -c "
import sys; sys.argv=['x']; sys.path[:0]=['research/sf60_diag/rollback','.','research/sizing','research/own_impact']
import hist180 as h, evaluate as ev
sys.argv=['evaluate.py','--rec','research/sf_ideas/nowcast/out/rec_nowcast.parquet','--limits','180','--variants','A','--kreal','$k','--procs','1','--out','research/sf_ideas/nowcast/out/hist/kr$k']
ev.main()" &
done
wait
