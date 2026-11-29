"""Isolated Round 2 replay and a policy trained on conditional execution payoff."""

from __future__ import annotations

from datetime import date
from hashlib import sha256
import json
import os
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd

from sf_harness.core import DatasetSplit
from sf_harness.market_index import connect, latest_market
from sf_harness.problems.live_market import GATE_FEATURES, PRICE, SETTLEMENT, Gate, LiveMarketProblem
from sf_harness.strategies.live_bots import BotOrders

FLOOR = date(2025, 7, 31)
START = date(2025, 9, 1)
STOP = date(2026, 7, 15)
LIMITS = np.array([-500, -100, -25, 0, 35, 65, 95, 130, 180, 260, 400, 1200])
SIDES = np.repeat([1, -1], len(LIMITS))
LEVELS = np.tile(LIMITS, 2)
K = 0.02


class Round2(LiveMarketProblem):
    name = "round2_captured"

    def load_split(self, zone):
        if zone != "dev":
            raise ValueError("Round 2 research replay is dev only")
        start = date.fromisoformat(os.environ.get("SF_ROUND2_SCORE_START", START.isoformat()))
        stop = date.fromisoformat(os.environ.get("SF_ROUND2_STOP", STOP.isoformat()))
        if not FLOOR <= start < stop:
            raise ValueError("Invalid Round 2 scoring bounds")
        warm, scored, hashes = [], [], []
        with connect(Path(os.environ["SF_MARKET_DB"])) as db:
            db.execute("BEGIN")
            game, revision = db.execute(
                "SELECT game_id, history_revision FROM games ORDER BY rowid DESC LIMIT 1"
            ).fetchone()
            releases = {row["delivery_utc"]: row for row in latest_market(db, game, FLOOR, stop)}
            briefs = db.execute(
                "SELECT * FROM briefs WHERE game_id=? AND history_revision=?"
                " AND delivery_day>=? AND delivery_day<? ORDER BY delivery_day, id",
                (game, revision, str(FLOOR), str(stop)),
            )
            for record in briefs:
                day = record["delivery_day"]
                brief, market = eligible_brief(record, releases, revision)
                if brief is None:
                    continue
                gate = Gate(brief, spread_history(db, game, revision, record))
                history_hash = pd.util.hash_pandas_object(gate.spreads, index=False).to_numpy()
                hashes.append([day, record["round_id"], market[0]["data_version"],
                               sha256(record["payload_json"].encode() + history_hash.tobytes()).hexdigest()])
                if day < str(start):
                    warm.append({"delivery_utc": brief["products"][0], "gate": gate})
                    continue
                constraints = brief["order_constraints"]
                for i, row in enumerate(market):
                    scored.append({
                        "delivery_utc": brief["products"][i], "gate": gate if i == 0 else None,
                        "buy_cap": constraints["max_buy_mw_per_product"],
                        "sell_cap": constraints["max_sell_mw_per_product"],
                        "price_floor": constraints["price_floor_eur_mwh"],
                        "price_cap": constraints["price_cap_eur_mwh"],
                        PRICE: row[PRICE], SETTLEMENT: row[SETTLEMENT],
                    })
        self.snapshot = {"floor": str(FLOOR), "start": str(start), "stop": str(stop),
                         "game": game, "revision": revision, "rounds": hashes}
        if not scored:
            raise ValueError("No matching settled Round 2 days in the scoring window")
        return DatasetSplit(
            zone, pd.DataFrame(warm, columns=["delivery_utc", "gate"]), pd.DataFrame(scored),
            SETTLEMENT, time_col="delivery_utc", feature_cols=list(GATE_FEATURES), rows_per_period=24,
        )

    def score(self, split, y_pred):
        output = super().score(split, y_pred)
        times = split.test_df["delivery_utc"].iloc[::24]
        # Read the result of the calendar classification at the daily scoring granularity.
        output.regimes = np.where(times.dt.dayofweek < 5, "weekday", "weekend").tolist()
        output.extra_metrics.update({"scored_days": len(times), "warmup_days": len(split.train_df)})
        return output


def eligible_brief(record, releases, revision):
    brief = json.loads(record["payload_json"])
    if brief.get("voided_by"):
        return None, None
    grid = pd.date_range(record["delivery_day"], periods=24, freq="h", tz="UTC")
    products = pd.to_datetime(brief["products"], utc=True)
    if not products.equals(grid):
        return None, None
    market = [releases.get(t.isoformat(timespec="microseconds")) for t in grid]
    if any(row is None or row["source_round_id"] != record["round_id"] or
           row["history_revision"] != revision or not row["realised_available"] or
           row[PRICE] is None or row[SETTLEMENT] is None for row in market):
        return None, None
    constraints = brief["order_constraints"]
    if (constraints["max_buy_mw_per_product"], constraints["max_sell_mw_per_product"],
            constraints["max_orders_per_side_per_product"]) != (60, 60, 10):
        raise ValueError(f"Unexpected Round 2 constraints on {record['delivery_day']}")
    brief["products"] = list(grid.to_pydatetime())
    return brief, market


def spread_history(db, game, revision, record):
    # Select the latest observed release for each prior day before applying
    # status filters so a later invalidation cannot revive an earlier release.
    rows = db.execute(
        """
        WITH available_at_brief AS (
            SELECT *, row_number() OVER (
                PARTITION BY delivery_day ORDER BY first_seen_utc DESC, id DESC
            ) AS vintage
            FROM releases
            WHERE game_id=? AND history_revision=? AND delivery_day>=? AND delivery_day<?
              AND first_seen_utc<=?
        )
        SELECT h.delivery_utc, h.day_ahead_price_eur_mwh, h.spread_eur_mwh
        FROM available_at_brief r JOIN hourly h ON h.release_id=r.id
        WHERE r.vintage=1 AND r.available AND r.voided_by IS NULL
          AND r.source_round_id IS NOT NULL AND h.realised_available AND h.delivery_end<=?
          AND h.day_ahead_price_eur_mwh IS NOT NULL AND h.spread_eur_mwh IS NOT NULL
        ORDER BY h.delivery_utc
        """,
        (game, revision, str(FLOOR), record["delivery_day"], record["first_seen_utc"], record["gate_utc"]),
    )
    history = pd.DataFrame.from_records((tuple(row) for row in rows), columns=["delivery_utc", "da", "spread"])
    history["delivery_utc"] = pd.to_datetime(history["delivery_utc"], utc=True)
    return history


def outlook_features(gate):
    """Provider medians and disagreement, plus forecast headroom and UTC hour."""
    from bot._v1_core import outlook_from_brief

    products = pd.DatetimeIndex(gate.brief["products"])
    outlook = outlook_from_brief(gate.brief)
    if outlook is None:
        return None
    outlook = outlook.reindex(products)
    levels, dispersion = [], []
    for technology in ("load", "wind", "solar"):
        values = outlook.filter(regex=rf"^{technology}_(?!installed_mw$)")
        levels.append(values.median(axis=1).to_numpy())
        dispersion.append((values.max(axis=1) - values.min(axis=1)).to_numpy())
    load, wind, solar = levels
    headroom = outlook["thermal_announced_mw"].to_numpy() - load + wind + solar
    daily_headroom = headroom.mean()
    return np.column_stack([
        np.eye(24)[products.hour], (products.dayofweek >= 5).astype(float),
        headroom, np.full(24, daily_headroom), headroom - daily_headroom,
        wind, solar, *dispersion,
    ])


def incumbent_orders(split):
    from bot import _v1_core

    empty = pd.DataFrame({"delivery_utc": pd.DatetimeIndex([], tz="UTC"), "da": [], "spread": []})
    recent_spreads = _v1_core.recent_spreads

    def round2_recent(spreads, days, windows=(14, 60)):
        if not spreads.empty:
            return recent_spreads(spreads, days, windows)
        dates = pd.DatetimeIndex(pd.to_datetime(days, utc=True).unique()).sort_values()
        hours = dates.repeat(24) + pd.to_timedelta(np.tile(np.arange(24), len(dates)), unit="h")
        return pd.DataFrame({"delivery_utc": hours, "recent_d7": 0.0,
                             **{f"recent_h{window}": 0.0 for window in windows}})

    # The first Round 2 gates have no matured prices. Use the model's
    # missing-feature value in place of its normal archive fallback.
    with (
        patch.object(_v1_core, "history_spreads", return_value=empty),
        patch.object(_v1_core, "recent_spreads", round2_recent),
    ):
        return BotOrders("active").fit_predict(split, {})


def payoff_orders(split, *, weekend_hour_pooling=False):
    feature_parts = []
    test = list(split.test_df["gate"].iloc[::24])
    for gate in split.train_df["gate"]:
        features = outlook_features(gate)
        if features is not None:
            feature_parts.append(pd.DataFrame(features, index=pd.DatetimeIndex(gate.brief["products"])))

    actions = np.zeros((len(split.test_df), 20, 3))
    for day, gate in enumerate(test):
        features = outlook_features(gate)
        if features is None:
            continue
        if feature_parts:
            X = pd.concat(feature_parts)
            joined = gate.spreads.set_index("delivery_utc").join(X, how="inner").dropna()
            if len(joined) >= 14 * 24:
                training = joined.iloc[:, 2:].to_numpy()
                products = pd.DatetimeIndex(gate.brief["products"])
                current = features
                if weekend_hour_pooling and products[0].day_of_week >= 5:
                    training = with_weekend_hours(training, joined.index)
                    current = with_weekend_hours(features, products)
                actions[day * 24:(day + 1) * 24, 0] = choose_orders(
                    training, joined["da"].to_numpy(),
                    joined["spread"].to_numpy(), current, gate.brief["order_constraints"],
                )
        feature_parts.append(pd.DataFrame(features, index=pd.DatetimeIndex(gate.brief["products"])))
    return actions


def with_weekend_hours(features, times):
    weekend_hours = np.eye(24)[times.hour] * (times.day_of_week >= 5)[:, None]
    return np.column_stack([features, weekend_hours])


def choose_orders(X, da, spread, features, constraints):
    from bot._v1_core import ridge_fit, ridge_predict

    lo, hi = constraints["price_floor_eur_mwh"], constraints["price_cap_eur_mwh"]
    levels = np.clip(LEVELS, lo, hi)
    fill = np.where(SIDES == 1, da[:, None] <= levels, da[:, None] >= levels)
    reward = fill * SIDES * spread[:, None]
    predicted = ridge_predict(ridge_fit(X, np.column_stack([reward, fill]), 100.0), features)
    edge, fill_rate = np.split(predicted, 2, axis=1)
    fill_rate = np.clip(fill_rate, 0.0, 1.0)
    caps = np.where(SIDES == 1, constraints["max_buy_mw_per_product"],
                    constraints["max_sell_mw_per_product"])
    volume = np.clip(edge / (2 * K * np.maximum(fill_rate, 0.05)), 0, caps)
    expected = volume * (edge - K * fill_rate * volume)
    expected = np.where((fill_rate >= 0.10) & np.isfinite(expected), expected, 0.0)
    hours = np.arange(len(features))
    best = np.argmax(expected, axis=1)
    mw = np.floor(volume[hours, best] * 1000) / 1000
    valid = np.isfinite(mw) & (expected[hours, best] > 0)
    return np.column_stack([
        np.where(valid, SIDES[best], 0), np.where(valid, levels[best], 0),
        np.where(valid, mw, 0),
    ])


class Incumbent:
    name = "round2_incumbent"
    DEFAULTS = {}

    def fit_predict(self, split, params):
        return incumbent_orders(split)


class PairedPolicy:
    name = "round2_direct_payoff"
    DEFAULTS = {"fit_execution_payoff": False}

    def fit_predict(self, split, params):
        if params["fit_execution_payoff"]:
            return payoff_orders(split)
        return incumbent_orders(split)


class PerfectExecution(PairedPolicy):
    """Give the same action grid the realised payoff and fill of each order."""

    name = "round2_perfect_execution"
    ORACLE = True

    def fit_predict(self, split, params):
        frame = split.test_df
        da = frame[PRICE].to_numpy()
        spread = frame[SETTLEMENT].to_numpy() - da
        levels = np.clip(LEVELS, frame["price_floor"].to_numpy()[:, None],
                         frame["price_cap"].to_numpy()[:, None])
        fill = np.where(SIDES == 1, da[:, None] <= levels, da[:, None] >= levels)
        edge = fill * SIDES * spread[:, None]
        caps = np.where(SIDES == 1, frame["buy_cap"].to_numpy()[:, None],
                        frame["sell_cap"].to_numpy()[:, None])
        volume = np.floor(np.clip(edge / (2 * K), 0, caps) * 1000) / 1000
        value = volume * (edge - K * volume)
        rows = np.arange(len(frame))
        best = np.argmax(value, axis=1)
        return np.column_stack((SIDES[best], levels[rows, best], volume[rows, best]))[:, None, :]


def main():
    import sf_harness.cli as cli
    from sf_harness import problems

    # Register only for this research entry point and preserve the deployed registry.
    registry = problems._build_registry
    with patch.object(problems, "_build_registry", side_effect=lambda: {**registry(), Round2.name: Round2()}):
        return cli.main()


if __name__ == "__main__":
    raise SystemExit(main())
