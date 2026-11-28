"""Matched dev panels for the V2RS wind shortfall experiment."""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from datetime import date
from functools import cache
from pathlib import Path

import numpy as np
import pandas as pd

from bot import _v1_core as v1, _v2_core as v2, backtest, fuel_live
from bot.features import OUTCOME_COLS, PROVIDERS, load_category
from sf_harness.core import DatasetSplit, EvaluationOutput, compute_data_fingerprint
from sf_harness.problems.live_market import Gate, PRICE, SETTLEMENT, LiveMarketProblem, load_replay

TIME = "delivery_utc"
WIND = "wind_mw"
WIND_INPUTS = [*(f"wind_{p}" for p in PROVIDERS), "wind_installed_mw"]
LIMITS = {"buy_cap": 20., "sell_cap": 20., "price_floor": -500., "price_cap": 1200., "order_count": 1}
ARCHIVE_START = pd.Timestamp("2023-07-01", tz="UTC")
ARCHIVE_STOP = pd.Timestamp("2024-12-31", tz="UTC")
SAME_POLL_GRACE = pd.Timedelta(seconds=1)


@cache
def archive_inputs():
    return v2.history_frame().reset_index()


@cache
def archive_quotes():
    quotes = load_category(v2._archive(), "commodity_quotes")
    cols = ["commodity", "trade_date", "delivery_date", "price"]
    return {pd.Timestamp(day).date().isoformat(): group[cols].to_dict("records")
            for day, group in quotes.groupby("delivery_date")}


@cache
def curves():
    from bot._v1_backtest import load_curves

    return load_curves(v2._archive())


@cache
def archive_split():
    rows = archive_inputs()
    rows = rows[rows[TIME].lt(ARCHIVE_STOP)].assign(**LIMITS)
    days = rows[TIME].dt.floor("D")
    settled = rows[[PRICE, SETTLEMENT, WIND]].notna().all(axis=1)
    complete = settled.groupby(days).transform("sum").eq(24) & days.map(days.value_counts()).eq(24)
    train = rows[rows[TIME].lt(ARCHIVE_START)].reset_index(drop=True)
    test = rows[complete & rows[TIME].ge(ARCHIVE_START)].reset_index(drop=True)
    features = [c for c in rows.columns if c not in {*OUTCOME_COLS, TIME}]
    return DatasetSplit("dev", train, test, SETTLEMENT, TIME, features)


def archive_brief(day):
    day = day.assign(end_utc=day[TIME] + pd.Timedelta(hours=1))
    brief = backtest.make_brief(day, "UTC", LIMITS["buy_cap"], LIMITS["price_floor"], LIMITS["price_cap"],
                                LIMITS["order_count"])
    brief["order_constraints"]["max_sell_mw_per_product"] = LIMITS["sell_cap"]
    # No outlook key: the production backtest path uses its archived gate_frame (including feeds).
    return brief


def attach_live_feeds(path, snapshot, contexts):
    payload = json.loads(path.read_bytes())
    if (payload["game"], payload["revision"]) != snapshot:
        raise ValueError("Live feeds do not match the pinned market-index game and revision")
    out = []
    for context in contexts:
        brief = context.brief
        gate = pd.Timestamp(brief["simulated_gate_at"])
        feed = payload["days"].get(str(brief["delivery_day"]), {})
        quotes = [q for q in feed.get("quotes", []) if pd.to_datetime(q["trade_date"], utc=True) <= gate]
        forecasts = [f for f in feed.get("forecasts", []) if pd.Timestamp(f["create_date_utc"]) <= gate]
        notices = [n for n in feed.get("notices", []) if pd.Timestamp(n["published_utc"]) <= gate]
        enriched = dict(brief, _fuel_quotes=quotes)
        if forecasts and "notices" in feed:
            enriched.update(_forecasts=forecasts, _notices=notices)
        out.append(Gate(enriched, context.spreads))
    return out


@cache
def live_wind(path, game, revision, versions):
    labels = {}
    with sqlite3.connect(path.as_uri() + "?mode=ro", uri=True) as db:
        db.execute("BEGIN")
        for rid, version, payload in db.execute(
            "SELECT source_round_id, data_version, payload_json FROM releases WHERE game_id=? AND history_revision=? "
            "AND available AND voided_by IS NULL AND complete ORDER BY id", (game, revision),
        ):
            if (rid, version) not in versions:
                continue
            for row in json.loads(payload).get("realised_fundamentals", []):
                if row.get("realised_available") and row.get(WIND) is not None:
                    labels[pd.Timestamp(row["delivery_start"])] = float(row[WIND])
    return labels


def attach_same_poll_prices(path, snapshot, contexts):
    """Recover the D−1 morning snapshot polled immediately after each open-round brief."""
    with sqlite3.connect(path.as_uri() + "?mode=ro", uri=True) as db:
        db.execute("BEGIN")
        briefs = {}
        for payload, seen in db.execute(
            "SELECT payload_json,first_seen_utc FROM briefs WHERE game_id=? AND history_revision=? "
            "AND json_extract(payload_json, '$.voided_by') IS NULL ORDER BY id",
            (snapshot["game"], snapshot["revision"]),
        ):
            captured = json.loads(payload)
            key = (str(captured["delivery_day"]), pd.Timestamp(captured["simulated_gate_at"]),
                   tuple(pd.to_datetime(captured["products"], utc=True)))
            briefs.setdefault(key, set()).add(pd.Timestamp(seen))
        out = []
        for context in contexts:
            day = str(context.brief["delivery_day"])
            gate = pd.Timestamp(context.brief["simulated_gate_at"])
            key = day, gate, tuple(pd.to_datetime(context.brief["products"], utc=True))
            if len(briefs[key]) != 1:
                raise ValueError(f"Ambiguous same-poll capture for {day}")
            seen, = briefs[key]
            prior = (pd.Timestamp(day) - pd.Timedelta(days=1)).date().isoformat()
            rows = db.execute(
                "SELECT h.delivery_utc,h.day_ahead_price_eur_mwh,h.spread_eur_mwh FROM hourly h "
                "JOIN releases r ON r.id=h.release_id WHERE r.game_id=? AND r.history_revision=? "
                "AND r.delivery_day=? AND r.first_seen_utc>? AND r.first_seen_utc<=? "
                "AND r.source_round_id IS NOT NULL AND r.available AND NOT r.complete AND r.voided_by IS NULL "
                "AND h.realised_available AND h.delivery_end<=? AND h.day_ahead_price_eur_mwh IS NOT NULL "
                "AND h.spread_eur_mwh IS NOT NULL ORDER BY r.first_seen_utc,r.id",
                (snapshot["game"], snapshot["revision"], prior, seen.isoformat(timespec="microseconds"),
                 (seen + SAME_POLL_GRACE).isoformat(timespec="microseconds"), gate.isoformat(timespec="microseconds")),
            ).fetchall()
            spreads = context.spreads
            if rows:
                morning = pd.DataFrame(rows, columns=[TIME, "da", "spread"])
                morning[TIME] = pd.to_datetime(morning[TIME], utc=True)
                spreads = pd.concat([spreads, morning], ignore_index=True).drop_duplicates(TIME, keep="last").sort_values(TIME)
            out.append(Gate(context.brief, spreads))
    return out


@cache
def live_split(db, feeds, start, stop):
    train, test, snapshot = load_replay(db, v2._archive(), start, stop)
    train, test = train.copy(), test.copy()
    observed = tuple(train["gate"]) + tuple(test["gate"].iloc[::24])
    observed = attach_same_poll_prices(db, snapshot, observed)
    enriched = attach_live_feeds(feeds, (snapshot["game"], snapshot["revision"]), observed)
    train["gate"] = enriched[:len(train)]
    test.loc[test.index[::24], "gate"] = pd.Series(enriched[len(train):], index=test.index[::24], dtype=object)
    wind = []
    for context in enriched[len(train):]:
        brief = context.brief
        outlook = v1.outlook_from_brief(brief)
        hours = pd.to_datetime(brief["products"], utc=True)
        wind.append(outlook.reindex(index=hours, columns=WIND_INPUTS) if outlook is not None
                    else pd.DataFrame(index=hours, columns=WIND_INPUTS, dtype=float))
    for col, values in pd.concat(wind).items():
        test[col] = values.to_numpy(float)
    versions = frozenset((rid, version) for rid, _, version in snapshot["rounds"])
    labels = live_wind(db, snapshot["game"], snapshot["revision"], versions)
    test[WIND] = test[TIME].map(labels)
    if test[WIND].isna().any():
        raise ValueError("Missing realised wind labels in the pinned live panel")
    snapshot = dict(snapshot, same_poll_grace_seconds=SAME_POLL_GRACE.total_seconds(),
                    feeds_sha256=hashlib.sha256(feeds.read_bytes()).hexdigest(),
                    sqlite_sha256=hashlib.sha256(db.read_bytes()).hexdigest())
    features = [c for c in test if c not in (TIME, PRICE, SETTLEMENT, WIND)]
    return DatasetSplit("dev", train, test, SETTLEMENT, TIME, features), snapshot


class WindTailReplay:
    metric_name = "daily_PnL_EUR"
    higher_is_better = True

    def __init__(self, panel):
        self.name = f"wind_tail_{panel}"
        self.live = panel == "live"

    def load_split(self, zone):
        if zone != "dev":
            raise ValueError("The wind tail replay is dev only")
        if not self.live:
            return archive_split()
        split, self.snapshot = live_split(
            Path(os.environ["SF_WIND_LIVE_DB"]).resolve(), Path(os.environ["SF_WIND_LIVE_FEEDS"]).resolve(),
            date(2025, 3, 29), date(2025, 5, 25),
        )
        return split

    def load_full_data(self, allow_holdout=False):
        if allow_holdout:
            raise ValueError("The wind tail replay is dev only")
        split = self.load_split("dev")
        return pd.concat([split.train_df, split.test_df], ignore_index=True)

    def selfcheck(self):
        from bot._v2_backtest import clear_book

        base, price, filled = clear_book([0, 80, 100], [0, 10, 20], [20, 10, 0], [("buy", 100., 15.)])
        return [*LiveMarketProblem().selfcheck(),
                ("archive clearing moves and fills", (base, price, filled[0]) == (80, 100, 15), str(filled))]

    def score(self, split, orders):
        from bot._v2_backtest import clear_book
        from bot.impact import REALISED_K_IMBALANCE
        from sf_harness.problems.live_market import orders_at_market

        rows = split.test_df
        da, settlement = rows[PRICE].to_numpy(float), rows[SETTLEMENT].to_numpy(float)
        if orders.ndim != 3 or orders.shape[0] != len(rows) or orders.shape[2] != 3 or not np.isfinite(orders).all():
            raise ValueError("Expected a finite hourly array of (side, limit, MW) orders")
        side, limit, volume = orders.transpose(2, 0, 1)
        if self.live:
            energy, pnl = orders_at_market(orders, da, settlement)
            config = dict(self.snapshot)
        else:
            energy, pnl = np.zeros(len(rows)), np.zeros(len(rows))
            books = curves()
            for i, stamp in enumerate(rows[TIME]):
                active = volume[i] > 0
                if not active.any():
                    continue
                book = [("buy" if s == 1 else "sell", p, q) for s, p, q in orders[i, active]]
                base, price, fill = clear_book(*books[stamp], book)
                net = side[i, active] @ fill
                energy[i] = net
                pnl[i] = net * (settlement[i] - da[i] - (price - base) - REALISED_K_IMBALANCE * net)
            config = {"impact": REALISED_K_IMBALANCE, "caps": LIMITS}
        days = rows[TIME].dt.floor("D")
        periods = days.iloc[::24].dt.strftime("%Y-%m-%d").tolist()
        config["archive"] = v2._archive().name
        feature_hashes = pd.util.hash_pandas_object(rows[[TIME, *[c for c in split.feature_cols if c != "gate"]]], index=False)
        config["feature_sha256"] = hashlib.sha256(feature_hashes.to_numpy().tobytes()).hexdigest()
        providers = rows[WIND_INPUTS[:-1]].to_numpy(float)
        event = rows[WIND].to_numpy() + 1000 < providers.min(axis=1)
        observation = {
            "total_PnL": float(pnl.sum()),
            "filled_MWh": float(np.abs(energy).sum()),
            "submitted_sell_MWh": float(volume[side == -1].sum()),
            "submitted_buy_MWh": float(volume[side == 1].sum()),
            "wind_shortfall_PnL": float(pnl[event].sum()),
            "other_hours_PnL": float(pnl[~event].sum()),
            "wind_shortfall_sell_MWh": float(volume[event][side[event] == -1].sum()),
        }
        if self.live:
            scored = [g.brief for g in rows["gate"].iloc[::24]]
            observation["days_with_reconstructed_forecast_feed"] = sum(bool(b.get("_forecasts")) for b in scored)
            observation["days_with_gate_eligible_fuel_quotes"] = sum(
                fuel_live.quote_values(b["_fuel_quotes"], pd.Timestamp(b["delivery_day"], tz="UTC"),
                                       pd.Timestamp(b["simulated_gate_at"])) is not None for b in scored
            )
        return EvaluationOutput(
            self.metric_name, True, periods, pnl.reshape(-1, 24).sum(axis=1),
            compute_data_fingerprint(self.name, split.zone, periods, np.column_stack((da, settlement, rows[WIND])), config),
            timestamps=rows[TIME].map(pd.Timestamp.isoformat).tolist(),
            regimes=["wind shortfall day" if short.any() else "no wind shortfall"
                     for short in event.reshape(-1, 24)], extra_metrics=observation,
            hourly_results={"pnl_eur": pnl.tolist(), "net_energy_mwh": energy.tolist()},
        )
