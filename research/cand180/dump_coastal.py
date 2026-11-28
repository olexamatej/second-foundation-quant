"""Dump the coastal-wind spread delta per UTC hour from origin/feat/live-round-inspector's harness.
Run from an export of that branch (git archive → /tmp/cand180/src, data/history symlinked):
  cd /tmp/cand180/src && PYTHONPATH=. CAND_OUT=/tmp/cand180/delta_<panel>.csv python -m sf_harness.cli eval --problem <panel> \
     --strategy research_dump:Dump --params '{"coastal_wind":true,"site":"English Channel"}' --no-causality-check --runs-dir /tmp/cand180/runs
(copy this file to /tmp/cand180/src/research_dump.py)"""
import atexit, os
import pandas as pd
from sf_harness.strategies.coastal_wind import V2RSCoastalWind
from sf_harness.problems.market import TIME

ROWS = []
atexit.register(lambda: pd.DataFrame(ROWS).to_csv(os.environ["CAND_OUT"], index=False))


class Dump(V2RSCoastalWind):
    name = "v2rs_coastal_dump"

    def adjust_spread(self, split, params, day, spread, cutoff, extras):
        base = V2RSCoastalWind.__mro__[1].adjust_spread(self, split, params, day, spread, cutoff, extras)
        new = super().adjust_spread(split, params, day, spread, cutoff, extras)
        for t, b, n in zip(day[TIME], base, new):
            ROWS.append({"delivery_utc": t, "s_base": float(b), "delta": float(n - b)})
        return new
