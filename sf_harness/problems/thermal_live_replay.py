"""Live-window replay that carries gate-filtered forecast and outage-notice feeds (dev only, observed prices).

Why: `market_full` briefs have no `_forecasts`/`_notices`, so the production policy silently falls back to the
no-extras model and the nuclear overlay returns exact zeros. This problem reuses wind_tail_replay's live panel
(captured briefs, same-poll D-1 morning settlements, realised labels) and attaches retrospectively fetched feed
rows, filtered per gate exactly as bot/run.py would have had them:
  forecasts: create_date_utc <= gate        (provider runs 17/9/1 h before the gate, hourly-mean pre-aggregated)
  notices:   published_utc   <= gate        (window [D-1, D+1], bot/run.py:140; post-gate revisions dropped here)
Scoring is the observed-price fill model of wind_tail_replay (no auction re-clearing).

Data lives in `sf_harness/problems/_thermal_live_feeds.py` (built by research/thermal_live_attrib/build_feeds.py).
"""

from __future__ import annotations

from datetime import date
from functools import cache
import hashlib
import os
from pathlib import Path

import pandas as pd

from bot import _v1_core as v1, _v2_core as v2
from sf_harness.core import DatasetSplit, harness_home
from sf_harness.problems import wind_tail_replay as wtr
from sf_harness.problems.live_market import Gate, load_replay

STOP = date(2026, 4, 25)  # exclusive; last captured settled day with pulled feeds is 2026-04-24


def _feeds():
    from sf_harness.problems import _thermal_live_feeds as data

    return data.load()


def attach_feeds(feeds, contexts):
    out = []
    for context in contexts:
        brief = context.brief
        gate = pd.Timestamp(brief["simulated_gate_at"])
        day = str(brief["delivery_day"])
        feed = feeds.get(day, {})
        forecasts = [f for f in feed.get("forecasts", []) if pd.Timestamp(f["create_date_utc"]) <= gate]
        notices = [n for n in feed.get("notices", []) if pd.Timestamp(n["published_utc"]) <= gate]
        enriched = dict(brief, _fuel_quotes=[])
        if forecasts and "notices" in feed:
            enriched.update(_forecasts=forecasts, _notices=notices)
        out.append(Gate(enriched, context.spreads))
    return out


@cache
def live_split(db: Path, start: date, stop: date, with_feeds: bool = True):
    feeds = _feeds() if with_feeds else {}
    train, test, snapshot = load_replay(db, v2._archive(), start, stop)
    train, test = train.copy(), test.copy()
    observed = tuple(train["gate"]) + tuple(test["gate"].iloc[::24])
    observed = wtr.attach_same_poll_prices(db, snapshot, observed)
    enriched = attach_feeds(feeds, observed)
    train["gate"] = enriched[:len(train)]
    test.loc[test.index[::24], "gate"] = pd.Series(enriched[len(train):], index=test.index[::24], dtype=object)
    wind = []
    for context in enriched[len(train):]:
        brief = context.brief
        outlook = v1.outlook_from_brief(brief)
        hours = pd.to_datetime(brief["products"], utc=True)
        wind.append(outlook.reindex(index=hours, columns=wtr.WIND_INPUTS) if outlook is not None
                    else pd.DataFrame(index=hours, columns=wtr.WIND_INPUTS, dtype=float))
    for col, values in pd.concat(wind).items():
        test[col] = values.to_numpy(float)
    versions = frozenset((rid, version) for rid, _, version in snapshot["rounds"])
    labels = wtr.live_wind(db, snapshot["game"], snapshot["revision"], versions)
    test[wtr.WIND] = test[wtr.TIME].map(labels)
    if test[wtr.WIND].isna().any():
        raise ValueError("Missing realised wind labels in the pinned live panel")
    scored = [g.brief for g in test["gate"].iloc[::24]]
    snapshot = dict(snapshot, same_poll_grace_seconds=wtr.SAME_POLL_GRACE.total_seconds(),
                    feeds_days=len(feeds), sqlite_sha256=hashlib.sha256(db.read_bytes()).hexdigest(),
                    scored_days_with_feed=sum(bool(b.get("_notices") is not None and b.get("_forecasts")) for b in scored))
    features = [c for c in test if c not in (wtr.TIME, wtr.PRICE, wtr.SETTLEMENT, wtr.WIND)]
    return DatasetSplit("dev", train, test, wtr.SETTLEMENT, wtr.TIME, features), snapshot


class ThermalLiveReplay(wtr.WindTailReplay):
    """Live panel with feeds. `start` is the first scored day; every earlier captured day only warms state."""

    def __init__(self, name: str, start: date, with_feeds: bool = True):
        super().__init__("live")
        self.name, self.start, self.with_feeds = name, start, with_feeds

    def load_split(self, zone):
        if zone != "dev":
            raise ValueError("The thermal live replay is dev only")
        db = Path(os.environ.get("SF_MARKET_DB", harness_home() / "data/market_index/live.sqlite3")).resolve()
        split, self.snapshot = live_split(db, self.start, STOP, self.with_feeds)
        return split
