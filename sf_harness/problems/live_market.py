"""Dev-only replay at the recorded auction and settlement prices."""

from __future__ import annotations

import json
import os
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from sf_harness.core import DatasetSplit, EvaluationOutput, compute_data_fingerprint, harness_home
from sf_harness.market_index import connect, latest_market

PRICE = "day_ahead_price_eur_mwh"
SETTLEMENT = "realised_price_eur_mwh"
GATE_FEATURES = ("gate", "buy_cap", "sell_cap", "price_floor", "price_cap")


@dataclass(frozen=True)
class Gate:
    brief: dict
    spreads: pd.DataFrame


def orders_at_market(actions: np.ndarray, da: np.ndarray, settlement: np.ndarray):
    side, limit, volume = actions.transpose(2, 0, 1)
    filled = ((side == 1) & (limit >= da[:, None])) | ((side == -1) & (limit <= da[:, None]))
    energy = np.sum(np.where(filled, side * volume, 0), axis=1)
    return energy, energy * (settlement - da)


def _price_history(path: Path) -> pd.DataFrame:
    from bot.backtest import load_prices, newest_archive

    archive = path if (path / "prices_hourly").is_dir() else newest_archive(path)
    return load_prices(archive)[["delivery_utc", "da", "spread"]].dropna()


@lru_cache(maxsize=1)
def load_replay(path: Path, history: Path, start: date, stop: date):
    archive = _price_history(history)
    with connect(path) as db:
        db.execute("BEGIN")
        game = db.execute("SELECT game_id FROM releases ORDER BY id DESC LIMIT 1").fetchone()
        if game is None:
            raise ValueError("The live market index is empty")
        game_id = game[0]
        revision = db.execute("SELECT history_revision FROM games WHERE game_id=?", (game_id,)).fetchone()[0]
        market = latest_market(db, game_id, date(2000, 1, 1), stop)
        briefs = {
            row["round_id"]: row for row in db.execute(
                "SELECT * FROM briefs WHERE game_id=? AND history_revision=? AND delivery_day < ?",
                (game_id, revision, stop.isoformat()),
            )
        }
        published = pd.DataFrame.from_records([
            {"delivery_utc": pd.Timestamp(row[0]), "end": pd.Timestamp(row[1]),
             "seen": pd.Timestamp(row[2]), "da": row[3], "spread": row[4]}
            for row in db.execute(
                "SELECT h.delivery_utc,h.delivery_end,r.first_seen_utc,h.day_ahead_price_eur_mwh,h.spread_eur_mwh"
                " FROM releases r JOIN hourly h ON h.release_id=r.id"
                " WHERE r.game_id=? AND r.history_revision=? AND r.source_round_id IS NOT NULL"
                " AND r.delivery_day < ? AND r.available AND r.voided_by IS NULL AND h.realised_available"
                " AND h.day_ahead_price_eur_mwh IS NOT NULL AND h.spread_eur_mwh IS NOT NULL"
                " ORDER BY r.first_seen_utc, r.id", (game_id, revision, stop.isoformat()),
            )
        ], columns=["delivery_utc", "end", "seen", "da", "spread"])

    days = defaultdict(list)
    for row in market:
        days[row["delivery_utc"][:10]].append(row)
    warmup, scored, fingerprint_rows = [], [], []
    for day, rows in sorted(days.items()):
        record = briefs.get(rows[0]["source_round_id"])
        if record is None or len(rows) != 24 or any(row["source_round_id"] != record["round_id"] for row in rows):
            continue
        brief = json.loads(record["payload_json"])
        if brief.get("voided_by"):
            continue
        brief["products"] = [datetime.fromisoformat(item) for item in brief["products"]]
        observed = [pd.Timestamp(row["delivery_utc"]) for row in rows]
        if list(map(pd.Timestamp, brief["products"])) != observed:
            continue
        gate = pd.Timestamp(record["gate_utc"])
        history_rows = archive[archive["delivery_utc"] + pd.Timedelta(hours=1) <= gate]
        if not published.empty:
            known = published[(published["end"] <= gate) & (published["seen"] <= pd.Timestamp(record["first_seen_utc"]))]
            history_rows = pd.concat([history_rows, known[["delivery_utc", "da", "spread"]]], ignore_index=True)
            history_rows = history_rows.drop_duplicates("delivery_utc", keep="last").sort_values("delivery_utc")
        context = Gate(brief, history_rows)
        if day < start.isoformat():
            warmup.append({"delivery_utc": observed[0], "gate": context})
            continue
        if any(not row["realised_available"] or row[PRICE] is None or row[SETTLEMENT] is None for row in rows):
            continue
        lim = brief["order_constraints"]
        for index, (row, hour) in enumerate(zip(rows, observed)):
            scored.append({
                "delivery_utc": hour,
                "gate": context if index == 0 else None,
                "buy_cap": float(lim.get("max_buy_mw_per_product") or 0),
                "sell_cap": float(lim.get("max_sell_mw_per_product") or 0),
                "price_floor": lim["price_floor_eur_mwh"],
                "price_cap": lim["price_cap_eur_mwh"],
                PRICE: row[PRICE], SETTLEMENT: row[SETTLEMENT],
            })
        fingerprint_rows.append([record["round_id"], record["gate_utc"], rows[0]["data_version"]])
    if not scored:
        raise ValueError("No fully settled rounds with a matching captured brief in this window")
    train = pd.DataFrame.from_records(warmup, columns=["delivery_utc", "gate"])
    return train, pd.DataFrame(scored), {"game": game_id, "revision": revision, "rounds": fingerprint_rows}


class LiveMarketProblem:
    name = "live_market"
    metric_name = "daily_PnL_EUR"
    higher_is_better = True

    def load_split(self, zone):
        if zone != "dev":
            raise ValueError("Live market replay is dev only")
        root = harness_home()
        db = Path(os.environ.get("SF_MARKET_DB", root / "data/market_index/live.sqlite3"))
        history = Path(os.environ.get("SF_LIVE_REPLAY_HISTORY", root / "data/history"))
        self.bounds = (date.fromisoformat(os.environ["SF_LIVE_REPLAY_START"]),
                       date.fromisoformat(os.environ["SF_LIVE_REPLAY_STOP"]))
        train, test, self.snapshot = load_replay(db, history, *self.bounds)
        return DatasetSplit(zone, train, test, SETTLEMENT, time_col="delivery_utc", feature_cols=list(GATE_FEATURES))

    def load_full_data(self, allow_holdout=False):
        if allow_holdout:
            raise ValueError("Live market replay is dev only")
        return self.load_split("dev").test_df

    def score(self, split, y_pred):
        frame = split.test_df
        da, settlement = frame[PRICE].to_numpy(float), frame[SETTLEMENT].to_numpy(float)
        if y_pred.ndim != 3 or y_pred.shape[0] != len(frame) or y_pred.shape[2] != 3 or not np.isfinite(y_pred).all():
            raise ValueError("Expected a finite hourly array of (side, limit, MW) orders")
        energy, pnl = orders_at_market(y_pred, da, settlement)
        periods = frame["delivery_utc"].dt.strftime("%Y-%m-%d").iloc[::24].tolist()
        return EvaluationOutput(
            self.metric_name, True, periods, pnl.reshape(-1, 24).sum(axis=1),
            compute_data_fingerprint(self.name, split.zone, periods, np.column_stack((da, settlement)), self.snapshot),
            timestamps=[t.isoformat() for t in frame["delivery_utc"]],
            extra_metrics={"total_PnL": float(pnl.sum())},
            hourly_results={"pnl_eur": pnl.tolist(), "net_energy_mwh": energy.tolist()},
        )

    def selfcheck(self):
        da = np.array([80., 80., 50., 55., -12., -20.])
        settlement = np.array([75., 70., 100., 20., -7., -17.2])
        actions = np.array([[[1, 85, 10]], [[-1, 80, 6]], [[1, 49, 4]],
                            [[-1, 56, 3]], [[1, -12, 2.5]], [[-1, -21, 1.5]]])
        energy, pnl = orders_at_market(actions, da, settlement)
        return [
            ("organizer's buy example", pnl[0] == -50, "buy settles at market price"),
            ("blind mixed fills and boundaries", np.array_equal(energy, [10, -6, 0, 0, 2.5, -1.5])
             and round(float(pnl.sum()), 2) == 18.30, "matches independent fixture"),
        ]
