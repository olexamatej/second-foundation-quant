"""Prepare only timestamped, gate-filtered hourly feature data for the remote dev job."""
from datetime import date, timedelta
import json
from pathlib import Path

import numpy as np
import pandas as pd

from bot.features import DA_WEIGHTS, PROVIDERS, TECHS, gate_inputs

START = date(2025, 8, 29)
DAYS = 87
GAME = "652d07ba-9d1d-4f63-80e6-b2dd3c6cd9de"


def fixture(cache, start=START, day_count=DAYS):
    days = {}
    for offset in range(day_count):
        day = start + timedelta(days=offset)
        feeds = [json.loads((cache / f"{kind}_{day}.json").read_bytes()) for kind in ("forecasts","notices")]
        forecasts, notices = feeds
        if any(f["game_id"] != GAME for f in feeds):
            raise ValueError(f"Game mismatch on {day}")
        if (forecasts["delivery_from"] != str(day) or not forecasts["days"][0]["complete"]
                or notices["window"] != "D-1..D+1" or notices["delivery_from"] != str(day-timedelta(days=1))
                or any(f["delivery_to"] != str(day+timedelta(days=1)) for f in feeds)):
            raise ValueError(f"Wrong delivery or notice window on {day}")
        hours = pd.date_range(str(day), periods=24, freq="h", tz="UTC")
        gate = hours[0] - pd.Timedelta(hours=12)
        issues = [gate-pd.Timedelta(hours=h) for h in (9,1)]
        quarters = pd.date_range(hours[0], periods=96, freq="15min")
        fc = pd.DataFrame(forecasts["rows"])
        fc["issue"] = pd.to_datetime(fc.create_date_utc, utc=True)
        fc["valid"] = pd.to_datetime(fc.value_date_utc, utc=True)
        fc = fc[fc.issue.isin(issues)].set_index(["technology","forecaster","issue","valid"])
        required = pd.MultiIndex.from_product([TECHS, PROVIDERS, issues, quarters])
        if not fc.index.is_unique or len(fc)!=len(required) or not np.isfinite(fc.value_mw.reindex(required)).all():
            raise ValueError(f"Missing or conflicting provider vintages on {day}")
        x = gate_inputs(hours, forecasts["rows"], notices["rows"])
        late = {f"{tech}_{p}":x[f"{tech}_{p}_l1"].tolist() for tech in TECHS for p in PROVIDERS}
        previous = {tech:sum(w*x[f"{tech}_{p}_l9"] for p,w in zip(PROVIDERS, DA_WEIGHTS[tech])).tolist()
                    for tech in TECHS}
        revisions = np.column_stack([x[f"wind_{p}_l1"]-x[f"wind_{p}_l9"] for p in PROVIDERS])
        agreement = (revisions.min(1)>0).astype(int) - (revisions.max(1)<0).astype(int)
        days[str(day)] = dict(late=late,previous=previous,returning=x.returning_outage_mw.tolist(),
                              agreement=agreement.tolist())
    return json.dumps(days, separators=(",",":"), allow_nan=False).encode()
