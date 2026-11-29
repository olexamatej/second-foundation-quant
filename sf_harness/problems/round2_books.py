"""Dev replay on captured 60 MW openings with a published team receipt for each hour."""

import hashlib
import json
import os
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from sf_harness.core import DatasetSplit, harness_home
from sf_harness.market_index import connect, latest_market, latest_own_results
from sf_harness.problems.live_market import GATE_FEATURES, PRICE, SETTLEMENT, Gate, LiveMarketProblem


FIRST = date(2025, 7, 31)
SCORE_FROM = date(2025, 9, 1)
STOP = date(2026, 7, 24)


def _published_history(db, game, revision, record):
    # Choose the latest release actually observed by this gate, including voids.
    # Applying status or settlement filters inside the window would revive stale rows.
    rows = db.execute("""
        WITH vintages AS (
            SELECT id, ROW_NUMBER() OVER (
                PARTITION BY delivery_day ORDER BY first_seen_utc DESC, id DESC
            ) AS position
            FROM releases WHERE game_id=? AND history_revision=?
            AND delivery_day>=? AND delivery_day<? AND first_seen_utc<=?
        )
        SELECT h.delivery_utc, h.day_ahead_price_eur_mwh, h.spread_eur_mwh
        FROM vintages v JOIN releases r ON r.id=v.id JOIN hourly h ON h.release_id=v.id
        WHERE v.position=1 AND r.available AND r.voided_by IS NULL AND r.source_round_id IS NOT NULL
        AND h.realised_available AND h.delivery_end<=? AND h.day_ahead_price_eur_mwh IS NOT NULL
        AND h.spread_eur_mwh IS NOT NULL ORDER BY h.delivery_utc
        """, (game, revision, FIRST.isoformat(), record["delivery_day"],
              record["first_seen_utc"], record["gate_utc"]))
    history = pd.DataFrame.from_records(rows, columns=["delivery_utc", "da", "spread"])
    history["delivery_utc"] = pd.to_datetime(history.delivery_utc, utc=True)
    return history


class Round2Books(LiveMarketProblem):
    name = "round2_books"

    def load_split(self, zone):
        if zone != "dev":
            raise ValueError("The round 2 receipt panel is dev only")
        path = Path(os.environ.get("SF_MARKET_DB", harness_home() / "data/market_index/live.sqlite3"))
        warm, scored, pending, fingerprints = [], [], [], []
        with connect(path) as db:
            db.execute("BEGIN")
            game, revision = db.execute(
                "SELECT game_id, history_revision FROM games ORDER BY rowid DESC LIMIT 1"
            ).fetchone()
            market = {pd.Timestamp(r["delivery_utc"]): r for r in latest_market(db, game, FIRST, STOP)}
            receipts = {pd.Timestamp(t): r for t, r in latest_own_results(db, game, FIRST, STOP).items()}
            records = db.execute("""
                SELECT * FROM briefs WHERE game_id=? AND history_revision=? AND delivery_day>=?
                AND delivery_day<? ORDER BY delivery_day,id
                """, (game, revision, FIRST.isoformat(), STOP.isoformat()))
            for record in records:
                raw = json.loads(record["payload_json"])
                grid = pd.date_range(record["delivery_day"], periods=24, freq="h", tz="UTC")
                products = pd.to_datetime(raw["products"], utc=True)
                if raw.get("voided_by") or not grid.equals(products):
                    continue
                hours = [market.get(t) for t in grid]
                if any(h is None or h["source_round_id"] != record["round_id"] for h in hours):
                    continue
                limits = raw["order_constraints"]
                if (limits["max_buy_mw_per_product"], limits["max_sell_mw_per_product"]) != (60, 60):
                    raise ValueError(f"Unexpected phase on {record['delivery_day']}")
                # An explicit allowlist prevents embedded lookbacks from entering either model path.
                brief = {k: raw[k] for k in ("delivery_day", "simulated_gate_at", "outlook", "order_constraints")}
                brief["products"] = list(grid.to_pydatetime())
                gate = Gate(brief, _published_history(db, game, revision, record))
                digest = hashlib.sha256(record["payload_json"].encode())
                digest.update(pd.util.hash_pandas_object(gate.spreads, index=False).to_numpy().tobytes())
                fingerprints.append((record["round_id"], digest.hexdigest()))
                if grid[0].date() < SCORE_FROM:
                    warm.append({"delivery_utc": grid[0], "gate": gate})
                    continue
                if any(not h["realised_available"] or h[PRICE] is None or h[SETTLEMENT] is None
                       or receipts.get(t, {}).get("net_energy_mwh") is None for t, h in zip(grid, hours)):
                    pending.append(gate)
                    continue
                for index, (t, hour) in enumerate(zip(grid, hours)):
                    receipt = receipts[t]
                    energy = receipt["net_energy_mwh"]
                    if abs(energy * (hour[SETTLEMENT] - hour[PRICE]) - receipt["pnl_eur"]) > 0.005:
                        raise ValueError(f"Published receipt differs from signed energy times spread at {t}")
                    if not limits["price_floor_eur_mwh"] <= hour[PRICE] <= limits["price_cap_eur_mwh"]:
                        raise ValueError(f"DA outside the price bounds at {t}")
                    scored.append({"delivery_utc": t, "gate": gate if index == 0 else None,
                                   "earlier_openings": tuple(pending) if index == 0 else (),
                                   "buy_cap": limits["max_buy_mw_per_product"],
                                   "sell_cap": limits["max_sell_mw_per_product"],
                                   "price_floor": limits["price_floor_eur_mwh"],
                                   "price_cap": limits["price_cap_eur_mwh"],
                                   PRICE: hour[PRICE], SETTLEMENT: hour[SETTLEMENT], "team_mwh": energy})
                pending.clear()
        if not scored:
            raise ValueError("No complete paired round 2 days")
        frame = pd.DataFrame(scored)
        self.snapshot = {"game": game, "revision": revision, "window": [str(FIRST), str(SCORE_FROM), str(STOP)],
                         "input_versions": fingerprints,
                         "team": hashlib.sha256(frame.team_mwh.to_numpy(float).tobytes()).hexdigest()}
        return DatasetSplit(zone, pd.DataFrame(warm, columns=["delivery_utc", "gate"]), frame, SETTLEMENT,
                            time_col="delivery_utc", feature_cols=[*GATE_FEATURES, "earlier_openings"])
