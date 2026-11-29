"""Extract gate-only quarter-hour wind differences and validate the opening hourly means."""
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd

from bot.features import DA_WEIGHTS, PROVIDERS

COHORT = "0f742d97e34adef8faffe9da2411fdab8513c6c2f5fc2edea42d09ac5fa870b6"


def prepare(fixture, output):
    data = fixture.read_bytes()
    if hashlib.sha256(data).hexdigest()!=COHORT:
        raise ValueError("Wrong cohort")
    cohort = json.loads(data)
    ramps = {}
    for day, *_ in cohort["train"]+cohort["test"]:
        opening = cohort["feeds"][day]["late"]
        path = Path("research/scripts/live_impact/cache_feeds") / f"forecasts_{day}.json"
        feed = json.loads(path.read_bytes())
        midnight = pd.Timestamp(day,tz="UTC")
        issue = midnight-pd.Timedelta(hours=13)
        records = pd.DataFrame([r for r in feed["rows"] if r["technology"]=="wind"])
        selected = records.loc[pd.to_datetime(records.create_date_utc,utc=True)==issue].copy()
        selected["time"] = pd.to_datetime(selected.value_date_utc,utc=True)
        table = selected.pivot(index="time",columns="forecaster",values="value_mw")
        expected = pd.date_range(midnight,periods=96,freq="15min")
        if not table.index.equals(expected) or set(table.columns)!=set(PROVIDERS):
            raise ValueError(f"Incomplete opening wind at {day}")
        values = table[list(PROVIDERS)].to_numpy().reshape(24,4,4)
        hourly = np.column_stack([opening["wind_"+provider] for provider in PROVIDERS])
        if not np.isfinite(values).all() or not np.allclose(hourly,values.mean(1),atol=.1,rtol=0):
            raise ValueError(f"Opening means differ at {day}")
        difference = (values[:,3,:]-values[:,0,:]) @ np.asarray(DA_WEIGHTS["wind"])
        ramps[day] = difference.tolist()
    raw = json.dumps(ramps,separators=(",",":"),allow_nan=False).encode()
    output.write_bytes(raw)
    print(len(ramps),"dates;",np.count_nonzero(list(ramps.values())),"nonzero hourly differences;",hashlib.sha256(raw).hexdigest())


if __name__=="__main__":
    prepare(Path(sys.argv[1]),Path(sys.argv[2]))
