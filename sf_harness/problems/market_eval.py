"""Dev-only market evaluation panels for historical archive and historical + captured live data.

Two datasets:
  - `market_historical`: complete settled days from the original history archive (`data/history`).
  - `market_full`: the same archive days plus all complete settled live days captured in `live.sqlite3`
    (with warmup from prior days).

Both expose the exact `Gate(brief, spreads)` interface consumed by `sf_harness.strategies.live_bots:*`
(and any custom `decide(brief, spreads)` strategy), so every bot strategy can be evaluated through
`sf-harness eval` locally on the VM or remotely on MetaCentrum.
"""

from __future__ import annotations

import json
import os
from collections import defaultdict
from datetime import date, datetime
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from bot.backtest import load_prices, make_brief, newest_archive
from sf_harness.core import DatasetSplit, EvaluationOutput, compute_data_fingerprint, harness_home
from sf_harness.market_index import connect, latest_market
from sf_harness.problems.live_market import (
    GATE_FEATURES,
    PRICE,
    SETTLEMENT,
    Gate,
    orders_at_market,
)

DEFAULT_ARCHIVE_START = date(2023, 7, 1)
DEFAULT_LIMIT_MW = 60.0
DEFAULT_PRICE_FLOOR = -500.0
DEFAULT_PRICE_CAP = 1200.0
DEFAULT_MAX_ORDERS = 10


def _resolve_archive(path: Path) -> Path:
    return path if (path / "prices_hourly").is_dir() else newest_archive(path)


def _archive_days(
    history_root: Path,
    start: date,
    stop: date | None,
    limit_mw: float,
    max_orders: int,
) -> tuple[pd.DataFrame, list[dict], list[dict], list[list], str]:
    archive = _resolve_archive(history_root)
    prices = load_prices(archive)
    spreads_all = prices[["delivery_utc", "da", "spread"]].dropna().reset_index(drop=True)
    ends = spreads_all["delivery_utc"] + pd.Timedelta(hours=1)

    warmup_rows: list[dict] = []
    scored_rows: list[dict] = []
    fp_rows: list[list] = []
    complete_days: list[str] = []

    for day_str, day_df in prices.groupby("delivery_day", sort=True):
        day_d = date.fromisoformat(str(day_str))
        if stop is not None and day_d >= stop:
            continue
        day_df = day_df.sort_values("delivery_utc").reset_index(drop=True)
        if len(day_df) != 24:
            continue
        if day_df[["da", "realised"]].isna().any().any():
            continue
        complete_days.append(str(day_str))
        brief = make_brief(
            day_df,
            "UTC",
            limit_mw,
            DEFAULT_PRICE_FLOOR,
            DEFAULT_PRICE_CAP,
            max_orders,
        )
        gate = pd.Timestamp(day_df["gate_utc"].iloc[0])
        hist_spreads = spreads_all[ends <= gate].reset_index(drop=True)
        context = Gate(brief, hist_spreads)
        if day_d < start:
            warmup_rows.append({"delivery_utc": day_df["delivery_utc"].iloc[0], "gate": context})
            continue
        for idx, row in enumerate(day_df.itertuples(index=False)):
            scored_rows.append(
                {
                    "delivery_utc": row.delivery_utc,
                    "gate": context if idx == 0 else None,
                    "buy_cap": float(limit_mw),
                    "sell_cap": float(limit_mw),
                    "price_floor": DEFAULT_PRICE_FLOOR,
                    "price_cap": DEFAULT_PRICE_CAP,
                    PRICE: float(row.da),
                    SETTLEMENT: float(row.realised),
                }
            )
        fp_rows.append(["archive", str(day_str), gate.isoformat()])

    return spreads_all, warmup_rows, scored_rows, fp_rows, archive.name, complete_days


def _live_days(
    db_path: Path,
    archive_spreads: pd.DataFrame,
    start: date,
    stop: date | None,
    archive_last_day: str | None,
) -> tuple[list[dict], list[dict], list[list], dict]:
    # Fail loudly: a missing DB used to score an archive-only window under the
    # market_full name (a stale MetaCentrum worker that never set SF_MARKET_DB).
    if not db_path.is_file():
        raise FileNotFoundError(f"market_full needs the live market DB, not found at {db_path} (set SF_MARKET_DB)")
    stop_bound = stop or date(2100, 1, 1)
    with connect(db_path) as db:
        db.execute("BEGIN")
        game = db.execute("SELECT game_id FROM releases ORDER BY id DESC LIMIT 1").fetchone()
        if game is None:
            return [], [], [], {"live_db": "empty"}
        game_id = game[0]
        revision = db.execute("SELECT history_revision FROM games WHERE game_id=?", (game_id,)).fetchone()[0]
        market = latest_market(db, game_id, date(2000, 1, 1), stop_bound)
        briefs = {
            row["round_id"]: row
            for row in db.execute(
                "SELECT * FROM briefs WHERE game_id=? AND history_revision=? AND delivery_day < ?",
                (game_id, revision, stop_bound.isoformat()),
            )
        }
        published = pd.DataFrame.from_records(
            [
                {
                    "delivery_utc": pd.Timestamp(row[0]),
                    "end": pd.Timestamp(row[1]),
                    "seen": pd.Timestamp(row[2]),
                    "da": row[3],
                    "spread": row[4],
                }
                for row in db.execute(
                    "SELECT h.delivery_utc,h.delivery_end,r.first_seen_utc,h.day_ahead_price_eur_mwh,h.spread_eur_mwh"
                    " FROM releases r JOIN hourly h ON h.release_id=r.id"
                    " WHERE r.game_id=? AND r.history_revision=? AND r.source_round_id IS NOT NULL"
                    " AND r.delivery_day < ? AND r.available AND r.voided_by IS NULL AND h.realised_available"
                    " AND h.day_ahead_price_eur_mwh IS NOT NULL AND h.spread_eur_mwh IS NOT NULL"
                    " ORDER BY r.first_seen_utc, r.id",
                    (game_id, revision, stop_bound.isoformat()),
                )
            ],
            columns=["delivery_utc", "end", "seen", "da", "spread"],
        )

    days: dict[str, list[dict]] = defaultdict(list)
    for row in market:
        days[row["delivery_utc"][:10]].append(row)

    arch_ends = archive_spreads["delivery_utc"] + pd.Timedelta(hours=1)
    warmup_rows: list[dict] = []
    scored_rows: list[dict] = []
    fp_rows: list[list] = []

    for day, rows in sorted(days.items()):
        # The final archive day has incomplete realised settlement; live rows
        # for the same UTC day are the complete captured version, not a duplicate.
        if archive_last_day is not None and day < archive_last_day:
            continue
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
        history_rows = archive_spreads[arch_ends <= gate]
        if not published.empty:
            known = published[(published["end"] <= gate) & (published["seen"] <= pd.Timestamp(record["first_seen_utc"]))]
            history_rows = pd.concat([history_rows, known[["delivery_utc", "da", "spread"]]], ignore_index=True)
            history_rows = history_rows.drop_duplicates("delivery_utc", keep="last").sort_values("delivery_utc")
        context = Gate(brief, history_rows)
        if day < start.isoformat():
            warmup_rows.append({"delivery_utc": observed[0], "gate": context})
            continue
        if any(not row["realised_available"] or row[PRICE] is None or row[SETTLEMENT] is None for row in rows):
            continue
        lim = brief["order_constraints"]
        for index, (row, hour) in enumerate(zip(rows, observed)):
            scored_rows.append(
                {
                    "delivery_utc": hour,
                    "gate": context if index == 0 else None,
                    "buy_cap": float(lim.get("max_buy_mw_per_product") or 0),
                    "sell_cap": float(lim.get("max_sell_mw_per_product") or 0),
                    "price_floor": lim["price_floor_eur_mwh"],
                    "price_cap": lim["price_cap_eur_mwh"],
                    PRICE: row[PRICE],
                    SETTLEMENT: row[SETTLEMENT],
                }
            )
        fp_rows.append(["live", record["round_id"], record["gate_utc"], rows[0]["data_version"]])

    return warmup_rows, scored_rows, fp_rows, {"game": game_id, "revision": revision}


@lru_cache(maxsize=4)
def load_market_panel(
    include_live: bool,
    history_root: Path,
    db_path: Path,
    start: date,
    stop: date | None,
    limit_mw: float,
    max_orders: int,
) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    archive_spreads, warmup, scored, fp_rows, archive_name, complete_archive_days = _archive_days(
        history_root, start, stop, limit_mw, max_orders
    )
    # Only a complete 24-hour settled day bounds live. The final archive day
    # has incomplete realised settlement and must not hide same-day live rows.
    archive_last = max(complete_archive_days, default=None)
    meta: dict = {
        "panel": "full" if include_live else "historical",
        "archive": archive_name,
        "limit_mw": limit_mw,
        "max_orders": max_orders,
        "start": start.isoformat(),
        "stop": stop.isoformat() if stop else None,
    }
    if include_live:
        live_warmup, live_scored, live_fp, live_meta = _live_days(
            db_path, archive_spreads, start, stop, archive_last
        )
        warmup.extend(live_warmup)
        scored.extend(live_scored)
        fp_rows.extend(live_fp)
        meta.update(live_meta)
        meta["live_days"] = len(live_fp)
    meta["archive_days"] = sum(1 for r in fp_rows if r[0] == "archive")
    meta["rounds"] = fp_rows
    if not scored:
        raise ValueError("No complete settled days available for this market evaluation window")
    train_df = pd.DataFrame.from_records(warmup, columns=["delivery_utc", "gate"])
    test_df = pd.DataFrame(scored)
    return train_df, test_df, meta


class MarketEvalProblem:
    """Dev-only market evaluation on historical archive or historical + captured live rounds."""

    metric_name = "daily_PnL_EUR"
    higher_is_better = True

    def __init__(self, include_live: bool) -> None:
        self.include_live = include_live
        self.name = "market_full" if include_live else "market_historical"
        self.snapshot: dict = {}

    def _window(self) -> tuple[date, date | None, float, int]:
        start_raw = os.environ.get("SF_MARKET_EVAL_START", "").strip()
        stop_raw = os.environ.get("SF_MARKET_EVAL_STOP", "").strip()
        start = date.fromisoformat(start_raw) if start_raw else DEFAULT_ARCHIVE_START
        stop = date.fromisoformat(stop_raw) if stop_raw else None
        limit_mw = float(os.environ.get("SF_MARKET_EVAL_LIMIT_MW", str(DEFAULT_LIMIT_MW)))
        max_orders = int(os.environ.get("SF_MARKET_EVAL_MAX_ORDERS", str(DEFAULT_MAX_ORDERS)))
        return start, stop, limit_mw, max_orders

    def load_split(self, zone: str) -> DatasetSplit:
        if zone != "dev":
            raise ValueError(f"{self.name} is dev only")
        root = harness_home()
        history = Path(os.environ.get("SF_LIVE_REPLAY_HISTORY", root / "data/history"))
        db = Path(os.environ.get("SF_MARKET_DB", root / "data/market_index/live.sqlite3"))
        start, stop, limit_mw, max_orders = self._window()
        train, test, self.snapshot = load_market_panel(
            self.include_live, history, db, start, stop, limit_mw, max_orders
        )
        return DatasetSplit(
            zone,
            train,
            test,
            SETTLEMENT,
            time_col="delivery_utc",
            feature_cols=list(GATE_FEATURES),
        )

    def load_full_data(self, allow_holdout: bool = False) -> pd.DataFrame:
        if allow_holdout:
            raise ValueError(f"{self.name} is dev only")
        return self.load_split("dev").test_df

    def score(self, split: DatasetSplit, y_pred: np.ndarray) -> EvaluationOutput:
        frame = split.test_df
        da = frame[PRICE].to_numpy(float)
        settlement = frame[SETTLEMENT].to_numpy(float)
        orders = np.asarray(y_pred, dtype=float)
        if orders.ndim != 3 or orders.shape[0] != len(frame) or orders.shape[2] != 3 or not np.isfinite(orders).all():
            raise ValueError("Expected a finite hourly array of (side, limit, MW) orders")
        energy, pnl = orders_at_market(orders, da, settlement)
        days = frame["delivery_utc"].iloc[::24].dt.strftime("%Y-%m-%d").tolist()
        daily = pnl.reshape(-1, 24).sum(axis=1)
        fp = compute_data_fingerprint(self.name, split.zone, days, settlement, self.snapshot)
        extra = {
            "total_PnL": float(pnl.sum()),
            "archive_days": float(self.snapshot.get("archive_days", 0)),
            "live_days": float(self.snapshot.get("live_days", 0)),
        }
        return EvaluationOutput(
            self.metric_name,
            self.higher_is_better,
            days,
            daily,
            fp,
            y_true=settlement,
            y_pred=energy,
            timestamps=frame["delivery_utc"].astype(str).tolist(),
            extra_metrics=extra,
            hourly_results={"pnl_eur": pnl.tolist(), "net_energy_mwh": energy.tolist()},
        )

    def selfcheck(self) -> list[tuple[str, bool, str]]:
        from sf_harness.problems.live_market import LiveMarketProblem

        return LiveMarketProblem().selfcheck()
