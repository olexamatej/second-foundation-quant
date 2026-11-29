"""Dump v2rb-hourly-da-bias limit-price delta (hourly bias − common bias) per UTC hour from the branch harness.
Copy to /tmp/cand180/src/research_dump_da.py; run like dump_coastal.py with --strategy research_dump_da:Dump --params '{"hourly_da_bias":true}'."""
import atexit, os
import numpy as np
import pandas as pd
from sf_harness.strategies import v2rb_replay as R
from sf_harness.problems.market import TIME

ROWS, LAST = [], {}
atexit.register(lambda: pd.DataFrame(ROWS).to_csv(os.environ["CAND_OUT"], index=False))
_orig = R.hourly_bias


def _wrap(recent_da, da_store, bias):
    out = _orig(recent_da, da_store, bias)
    LAST["d"] = np.asarray(out, float) - bias
    return out


R.hourly_bias = _wrap


class Dump(R.V2RBReplay):
    name = "v2rb_hourly_dump"

    def adjust_spread(self, split, params, day, spread, cutoff, extras):
        d = LAST.pop("d", None)
        if d is not None:
            for t in day[TIME]:
                ROWS.append({"delivery_utc": t, "d_delta": float(d[t.hour])})
        return spread
