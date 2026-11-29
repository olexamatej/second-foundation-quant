"""Reduce the scoped organizer backfill to outcome-free, hour-indexed gate features."""
from datetime import date, timedelta
import json
from pathlib import Path

import numpy as np
import pandas as pd

from bot.features import DA_WEIGHTS, PROVIDERS, TECHS, gate_inputs

START = date(2025, 8, 29)
STOP = date(2025, 9, 27)
GAME = "652d07ba-9d1d-4f63-80e6-b2dd3c6cd9de"


def features(cache):
    days = {}
    day = START - timedelta(days=60)
    while day < STOP:
        f, n = [json.loads((cache / f"{kind}_{day}.json").read_text()) for kind in ("forecasts", "notices")]
        hours = pd.date_range(str(day), periods=24, freq="h", tz="UTC")
        gate = hours[0] - pd.Timedelta(hours=12)
        if (not f["days"][0]["complete"] or any(feed["game_id"] != GAME or not any(
                d["delivery_day"] == str(day) and d["row_count"] == len(feed["rows"])
                for d in feed["days"]) for feed in (f, n))):
            raise ValueError(f"Feed coverage or game mismatch {day}")
        fc = pd.DataFrame(f["rows"])
        delivery = pd.to_datetime(fc.value_date_utc, utc=True)
        issued = pd.to_datetime(fc.create_date_utc, utc=True)
        required = fc[(issued.isin([gate - pd.Timedelta(hours=i) for i in (9, 1)]))
                      & (delivery.dt.normalize() == hours[0])].copy()
        if (len(required) != 2*96*len(TECHS)*len(PROVIDERS)
                or required.duplicated(["technology","forecaster","create_date_utc","value_date_utc"]).any()
                or set(required.technology) != set(TECHS) or set(required.forecaster) != set(PROVIDERS)
                or set(pd.to_datetime(required.value_date_utc, utc=True)) != set(pd.date_range(hours[0], periods=96, freq="15min"))
                or not np.isfinite(required.value_mw).all()):
            raise ValueError(f"Incomplete exact vintages {day}")
        x = gate_inputs(hours, f["rows"], n["rows"])
        late = {f"{tech}_{p}": x[f"{tech}_{p}_l1"].tolist() for tech in TECHS for p in PROVIDERS}
        previous = {tech: sum(w*x[f"{tech}_{p}_l9"] for p,w in zip(PROVIDERS,DA_WEIGHTS[tech])).tolist()
                    for tech in TECHS}
        rev = np.column_stack([x[f"wind_{p}_l1"]-x[f"wind_{p}_l9"] for p in PROVIDERS])
        agree = (rev.min(1)>0).astype(int) - (rev.max(1)<0).astype(int)
        days[str(day)] = dict(late=late, previous=previous, returning=x.returning_outage_mw.tolist(),
                              agreement=agree.tolist())
        day += timedelta(days=1)
    return json.dumps(days, separators=(",",":"), allow_nan=False).encode()
