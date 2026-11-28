"""Separate historical auction backtest and observed-market shadow replay."""

from __future__ import annotations

import hashlib
import json
import os
from datetime import date
from functools import cache
from pathlib import Path

import numpy as np
import pandas as pd

from bot import _v2_core as v2
from bot._v1_backtest import load_curves
from bot._v2_backtest import clear_book
from bot.backtest import settle
from bot.features import OUTCOME_COLS, PROVIDERS, RUN_LEADS_H, TECHS
from bot.impact import REALISED_K_IMBALANCE
from sf_harness.core import DatasetSplit, EvaluationOutput, compute_data_fingerprint, harness_home
from sf_harness.market_index import connect, latest_market

TARGET = "realised_price_eur_mwh"
DA = "day_ahead_price_eur_mwh"
TIME = "delivery_utc"
LIMITS = ("max_buy_mw_per_product", "max_sell_mw_per_product", "max_orders_per_side_per_product",
          "price_floor_eur_mwh", "price_cap_eur_mwh")
MAX_ORDERS_PER_SIDE = 16
OUTLOOK = (*(f"{tech}_{provider}" for tech in TECHS for provider in PROVIDERS),
           "solar_installed_mw", "wind_installed_mw", "thermal_announced_mw")
GATE_FEEDS = (*v2.EXTRA_COLS, *(f"wind_{provider}_l{lead}" for lead in RUN_LEADS_H for provider in PROVIDERS))


@cache
def archive_frame() -> pd.DataFrame:
    frame = v2.history_frame().reset_index()
    return frame.assign(end_utc=frame[TIME] + pd.Timedelta(hours=1))


@cache
def archive_curves() -> dict:
    return load_curves(v2._archive())


def live_payload() -> dict:
    if path := os.getenv("SF_SWARM_LIVE"):
        return json.loads(Path(path).read_text())
    with connect(harness_home() / "data/market_index/live.sqlite3") as db:
        db.execute("BEGIN")
        game = db.execute("SELECT game_id, history_revision FROM games ORDER BY rowid DESC LIMIT 1").fetchone()
        market = latest_market(db, game["game_id"], date(2025, 1, 1), date(2035, 1, 1))
        briefs = [
            json.loads(row[0]) for row in db.execute(
                "SELECT payload_json FROM briefs WHERE game_id=? AND history_revision=? ORDER BY id", tuple(game)
            )
        ]
    return {"market": market, "briefs": briefs}


def live_frame() -> pd.DataFrame:
    payload = live_payload()
    prices = pd.DataFrame(payload["market"])
    if prices.empty:
        raise ValueError("The live snapshot contains no released market prices")
    prices[TIME] = pd.to_datetime(prices[TIME], utc=True)
    prices["end_utc"] = pd.to_datetime(prices["delivery_end"], utc=True)
    prices = prices.set_index(TIME)
    days = {}
    for brief in payload["briefs"]:
        if brief.get("voided_by") or not brief.get("outlook"):
            continue
        outlook = pd.DataFrame(brief["outlook"])[[TIME, *OUTLOOK]]
        outlook[TIME] = pd.to_datetime(outlook[TIME], utc=True)
        outlook = outlook.set_index(TIME)
        products = pd.DatetimeIndex(pd.to_datetime(brief["products"], utc=True))
        if len(products) != 24 or not outlook.index.is_unique or not products.isin(outlook.index).all():
            continue
        day = outlook.loc[products].join(
            prices[["end_utc", DA, TARGET, "spread_eur_mwh", "realised_available"]]
        )
        if not day["realised_available"].eq(1).all() or day[[DA, TARGET, *OUTLOOK]].isna().any().any():
            continue
        limits = brief["order_constraints"]
        days[brief["delivery_day"]] = day.drop(columns="realised_available").assign(
            gate_utc=pd.Timestamp(brief["simulated_gate_at"]), **{k: limits[k] for k in LIMITS}
        )
    if not days:
        raise ValueError("The live snapshot has no complete settled days with gate briefs")
    frame = pd.concat(days.values()).sort_index()
    frame.index.name = TIME
    if payload.get("gate_features"):
        gate = pd.DataFrame(payload["gate_features"])[[TIME, *GATE_FEEDS]]
        gate[TIME] = pd.to_datetime(gate[TIME], utc=True, format="ISO8601")
        frame = frame.join(gate.set_index(TIME), validate="one_to_one")
    # Match the archive's gate-known DA blend used by the common v2 feature design.
    return v2.with_da_view(frame).reset_index()


class MarketProblem:
    metric_name = "daily_PnL"
    higher_is_better = True
    risk_penalty = 0.0

    def __init__(self, name: str, historical_cap: float | None) -> None:
        self.name = name
        self.historical_cap = historical_cap

    def selfcheck(self) -> list[tuple[str, bool, str]]:
        buy = settle("buy", 80.0, 10.0, 80.0, 75.0)
        sell = settle("sell", 80.0, 10.0, 80.0, 75.0)
        miss = settle("buy", 79.0, 10.0, 80.0, 75.0)
        curve = ([0, 80, 100], [0, 10, 20], [20, 10, 0])
        base, clearing, fill = clear_book(*curve, [("buy", 100.0, 15.0)])
        return [
            ("Buy 10 MW at 80 with settlement 75", buy == (10.0, -50.0), str(buy)),
            ("Sell 10 MW at 80 with settlement 75", sell == (-10.0, 50.0), str(sell)),
            ("Buy below clearing misses", miss == (0.0, 0.0), str(miss)),
            ("In-curve bid fills and contributes market impact", (base, clearing, fill[0]) == (80, 100, 15),
             str((base, clearing, fill[0]))),
        ]

    def load_split(self, zone: str) -> DatasetSplit:
        if zone != "dev":
            raise ValueError("This market protocol implements only the declared dev panels")
        history = archive_frame()
        if self.historical_cap is None:
            test = live_frame()
            train = history[history[TIME] < test[TIME].min()]
        else:
            start, end = pd.Timestamp("2024-04-01", tz="UTC"), pd.Timestamp("2024-10-01", tz="UTC")
            train = history[history[TIME] < start]
            test = history[history[TIME].ge(start) & history[TIME].lt(end)].assign(
                max_buy_mw_per_product=self.historical_cap,
                max_sell_mw_per_product=self.historical_cap,
                max_orders_per_side_per_product=1,
                price_floor_eur_mwh=-500.0,
                price_cap_eur_mwh=1200.0,
            )
        # Opening prices, realised fundamentals, outcomes and total cleared volume are ex post.
        if not test[LIMITS[2]].between(1, MAX_ORDERS_PER_SIDE).all():
            raise ValueError("Unsupported order count in market limits")
        outcomes = set(OUTCOME_COLS) | {"end_utc"}
        features = [c for c in test if c not in outcomes and c != TIME]
        return DatasetSplit(zone, train.reset_index(drop=True), test.reset_index(drop=True), TARGET, TIME, features)

    def load_full_data(self, allow_holdout: bool = False) -> pd.DataFrame:
        split = self.load_split("dev")
        return pd.concat([split.train_df, split.test_df], ignore_index=True)

    def score(self, split: DatasetSplit, y_pred: np.ndarray) -> EvaluationOutput:
        rows = split.test_df
        pred = np.asarray(y_pred)
        slots = MAX_ORDERS_PER_SIDE * 2
        if pred.shape != (len(rows), slots, 2) or not np.isfinite(pred).all():
            raise ValueError("Expected finite [hour, order slot, (limit price, signed MW)] predictions")
        prices, signed = pred[..., 0], pred[..., 1]
        order_counts = rows[LIMITS[2]].to_numpy()
        if (
            ((signed != 0) & (
                (prices < rows[LIMITS[3]].to_numpy()[:, None])
                | (prices > rows[LIMITS[4]].to_numpy()[:, None])
            )).any()
            or ((signed > 0).sum(axis=1) > order_counts).any()
            or ((signed < 0).sum(axis=1) > order_counts).any()
            or ((signed.clip(min=0).sum(axis=1) - rows[LIMITS[0]].to_numpy()) > 1e-8).any()
            or (((-signed).clip(min=0).sum(axis=1) - rows[LIMITS[1]].to_numpy()) > 1e-8).any()
        ):
            raise ValueError("Order book exceeds a market price, count or volume limit")
        historical = self.historical_cap is not None
        curves = archive_curves() if historical else {}
        hourly_pnl = np.zeros(len(rows))
        total_filled = 0.0
        total_orders = 0
        for i, (stamp, da, realised) in enumerate(rows[[TIME, DA, TARGET]].itertuples(index=False, name=None)):
            orders = [("buy" if mw > 0 else "sell", price, abs(mw)) for price, mw in pred[i] if mw]
            if not orders:
                continue
            total_orders += len(orders)
            if historical:
                if stamp not in curves:
                    raise ValueError(f"Missing historical auction curve at {stamp}")
                base, clearing, filled = clear_book(*curves[stamp], orders)
                net = sum(f if order[0] == "buy" else -f for f, order in zip(filled, orders))
                spread = realised - da - (clearing - base) - REALISED_K_IMBALANCE * net
                hourly_pnl[i] = net * spread
            else:
                net = 0.0
                for order in orders:
                    signed, pnl = settle(*order, da, realised)
                    net += signed
                    hourly_pnl[i] += pnl
            total_filled += abs(net)
        days = rows[TIME].dt.floor("D")
        counts = days.value_counts()
        if not counts.eq(24).all() or rows[[DA, TARGET]].isna().any().any():
            raise ValueError("Scoring requires complete, settled UTC delivery days")
        periods = [d.date().isoformat() for d in days.iloc[::24]]
        material = rows[[TIME, DA, TARGET, *split.feature_cols]]
        row_hashes = pd.util.hash_pandas_object(material, index=False).to_numpy()
        fp = compute_data_fingerprint(self.name, split.zone, periods, None, {
            "inputs": hashlib.sha256(row_hashes.tobytes()).hexdigest(),
            "archive": v2._archive().name, "impact": REALISED_K_IMBALANCE if historical else 0,
        })
        return EvaluationOutput(
            self.metric_name, True, periods, hourly_pnl.reshape(-1, 24).sum(axis=1), fp,
            regimes=[f"{'weekend' if d.dayofweek >= 5 else 'weekday'} · Q{d.quarter}" for d in days.iloc[::24]],
            extra_metrics={"total_PnL": float(hourly_pnl.sum()), "filled_MWh": total_filled, "orders": total_orders},
        )
