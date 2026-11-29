"""Dev-only replay of a released prior-morning solar correction."""

from datetime import date
from dataclasses import replace
import hashlib
import json
import math
import os
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd

from bot import strategy_v2rd
from bot.features import DA_WEIGHTS, PROVIDERS, SPREAD_PER_MW
from sf_harness.core import harness_home
from sf_harness.market_index import connect
from sf_harness.problems.live_market import PRICE, SETTLEMENT, Gate
from sf_harness.problems.thermal_live_replay import ThermalLiveReplay
from sf_harness.problems.wind_tail_replay import SAME_POLL_GRACE, TIME
from sf_harness.strategies.live_bots import BotOrders

MISS = "_prior_solar_morning_miss"
ORACLE_MISS = "current_solar_daily_miss"
PRODUCT_HOURS = (8, 9, 10)
START = date(2026, 2, 10)
STOP = date(2026, 4, 25)
SHRINKAGE = 0.20


def blend(row):
    values = [row.get(f"solar_{provider}") for provider in PROVIDERS]
    if any(v is None or not math.isfinite(v) or v < 0 for v in values):
        return None
    return float(np.dot(values, DA_WEIGHTS["solar"]))


def opening_solar(brief):
    return {pd.Timestamp(row.get("delivery_start") or row["delivery_utc"]): blend(row)
            for row in brief["outlook"]}


def release_miss(payload, opening, hours, cutoff=None):
    """Measure the ratio with the exact requested products and opening forecast."""
    values = {}
    for row in payload.get("realised_fundamentals", ()):
        start, end = pd.Timestamp(row["delivery_start"]), pd.Timestamp(row["delivery_end"])
        value = row.get("solar_mw")
        if (start in hours and end == start + pd.Timedelta(hours=1) and (cutoff is None or end <= cutoff)
                and row.get("realised_available") and value is not None and math.isfinite(value) and value >= 0):
            values[start] = value
    if any(t not in values or opening.get(t) is None for t in hours):
        return None
    mean_forecast = sum(opening[t] for t in hours) / len(hours)
    if mean_forecast <= 0:
        return None
    return sum(values.values()) / (len(hours) * mean_forecast) - 1


def load_receipts(path, snapshot, split):
    game, revision = snapshot["game"], snapshot["revision"]
    contexts = list(split.test_df["gate"].iloc[::24])
    pins = {pd.Timestamp(gate): (round_id, version) for round_id, gate, version in snapshot["rounds"]}
    with connect(path) as db:
        db.execute("BEGIN")
        openings = {}
        for row in db.execute(
            "SELECT round_id, first_seen_utc, payload_json FROM briefs WHERE game_id=? AND history_revision=?",
            (game, revision),
        ):
            brief = json.loads(row["payload_json"])
            if not brief.get("voided_by") and brief.get("outlook"):
                openings[row["round_id"]] = pd.Timestamp(row["first_seen_utc"]), opening_solar(brief)

        inputs = []
        for context in contexts:
            brief = context.brief
            gate = pd.Timestamp(brief["simulated_gate_at"])
            round_id, version = pins[gate]
            seen, today_opening = openings.get(round_id, (None, {}))
            today_hours = tuple(pd.to_datetime(brief["products"], utc=True))
            prev_day = min(today_hours).normalize() - pd.Timedelta(days=1)
            morning = tuple(prev_day + pd.Timedelta(hours=h) for h in PRODUCT_HOURS)
            observed_miss = None
            if seen is not None and brief.get("_forecasts") and "_notices" in brief:
                receipts = db.execute(
                    "SELECT source_round_id, first_seen_utc, payload_json, available, complete, voided_by FROM releases"
                    " WHERE game_id=? AND history_revision=? AND delivery_day=?"
                    " AND first_seen_utc<=?"
                    " ORDER BY first_seen_utc DESC, id DESC",
                    (game, revision, prev_day.date().isoformat(),
                     (seen + SAME_POLL_GRACE).isoformat(timespec="microseconds")),
                )
                latest = receipts.fetchone()
                if (latest and latest["available"] and not latest["complete"]
                        and latest["voided_by"] is None and latest["source_round_id"] in openings):
                    prior_seen, prior_opening = openings[latest["source_round_id"]]
                    captured = pd.Timestamp(latest["first_seen_utc"])
                    if prior_seen <= captured:
                        observed_miss = release_miss(json.loads(latest["payload_json"]), prior_opening, morning, gate)

            truth = db.execute(
                "SELECT payload_json FROM releases WHERE game_id=? AND history_revision=?"
                " AND source_round_id=? AND data_version=? AND complete AND available AND voided_by IS NULL"
                " ORDER BY id DESC LIMIT 1", (game, revision, round_id, version),
            ).fetchone()
            oracle_miss = release_miss(json.loads(truth[0]), today_opening, today_hours) if truth else None
            inputs.append((observed_miss, oracle_miss))
    return contexts, inputs


class SolarMorningReplay(ThermalLiveReplay):
    def __init__(self):
        super().__init__("solar_morning_live", START)

    def load_split(self, zone):
        split = super().load_split(zone)
        db = Path(os.environ.get("SF_MARKET_DB", harness_home() / "data/market_index/live.sqlite3")).resolve()
        contexts, inputs = load_receipts(db, self.snapshot, split)
        blocks = split.test_df.copy()
        blocks.loc[blocks.index[::24], "gate"] = pd.Series(
            [Gate(dict(ctx.brief, **{MISS: value}), ctx.spreads)
             for ctx, (value, _) in zip(contexts, inputs, strict=True)],
            index=blocks.index[::24], dtype=object,
        )
        blocks[ORACLE_MISS] = np.repeat([math.nan if v is None else v for _, v in inputs], 24)
        # The full SQLite file digest changes as unrelated delivery days are indexed.
        # Hash the actual replay inputs, including the warm-up that sets the bot's state.
        digest = hashlib.sha256()
        for context in [*split.train_df.gate, *blocks.gate.iloc[::24]]:
            digest.update(json.dumps(context.brief, sort_keys=True, default=str).encode())
            digest.update(pd.util.hash_pandas_object(context.spreads, index=False).to_numpy().tobytes())
        self.snapshot.pop("sqlite_sha256")
        self.snapshot = dict(self.snapshot, solar_morning_inputs=inputs, replay_gate_sha256=digest.hexdigest())
        return replace(split, test_df=blocks)

    def score(self, split, orders):
        result = super().score(split, orders)
        rows = split.test_df
        has_receipt = np.array([c.brief[MISS] is not None for c in rows.gate.iloc[::24]])
        truth = rows[SETTLEMENT] - rows[PRICE]
        buy, sell = rows.buy_cap, rows.sell_cap
        perfect = np.where(truth > 0, truth * buy, -truth * sell)
        pnl = np.array(result.hourly_results["pnl_eur"]).reshape(-1, 24)
        caps = np.maximum(buy.to_numpy()[::24], sell.to_numpy()[::24])
        return replace(
            result,
            regimes=["Verified morning solar" if ok else "Missing morning solar" for ok in has_receipt],
            extra_metrics=dict(result.extra_metrics, oracle_PnL=float(perfect.sum()),
                               verified_solar_days=float(has_receipt.sum()),
                               verified_solar_days_60MW=float((has_receipt & (caps == 60)).sum()),
                               verified_solar_days_180MW=float((has_receipt & (caps == 180)).sum()),
                               oracle_solar_days=float((has_receipt & np.isfinite(rows[ORACLE_MISS].to_numpy()[::24])).sum()),
                               daylight_PnL=float(pnl[:, 6:20].sum())),
        )


class SolarMorning(BotOrders):
    name = "solar_morning"
    DEFAULTS = {"morning_solar": False}

    def __init__(self):
        super().__init__("active")
        self.name = type(self).name

    def fit_predict(self, split, params):
        if not params["morning_solar"]:
            return super().fit_predict(split, params)

        book = strategy_v2rd.book

        def book_with_solar(brief, prediction, shift):
            miss = brief.get(MISS)
            if miss is None:
                return book(brief, prediction, shift)
            solar = opening_solar(brief)
            aligned = prediction[TIME].map(solar).fillna(0.0)
            adjustment = SPREAD_PER_MW["solar"] * max(-1.0, SHRINKAGE * miss) * aligned
            return book(brief, prediction.assign(s_hat=prediction.s_hat + adjustment), shift)

        with patch.object(strategy_v2rd, "book", book_with_solar):
            return super().fit_predict(split, params)


class SolarMorningOracle(SolarMorning):
    """Ceiling screen with the exact realised daily amplitude on eligible days."""

    name = "solar_morning_oracle"
    ORACLE = True

    def fit_predict(self, split, params):
        forecast = split.test_df.copy()
        first = forecast.index[::24]
        forecast.loc[first, "gate"] = pd.Series(
            [Gate(dict(ctx.brief, **{MISS: miss / SHRINKAGE
                                     if ctx.brief[MISS] is not None and np.isfinite(miss) else None}), ctx.spreads)
             for ctx, miss in zip(forecast.loc[first, "gate"], forecast.loc[first, ORACLE_MISS], strict=True)],
            index=first, dtype=object,
        )
        return super().fit_predict(replace(split, test_df=forecast), {"morning_solar": True})


STRATEGY = SolarMorning()
ORACLE = SolarMorningOracle()
