"""Cold-start replay from original round briefs and organizer-settled hourly prices."""

import gzip
from hashlib import sha256
import json
import os
from pathlib import Path

import numpy as np
import pandas as pd

from sf_harness.core import DatasetSplit, harness_home
from sf_harness.problems.live_market import GATE_FEATURES, PRICE, SETTLEMENT, Gate, LiveMarketProblem
from sf_harness.problems.round2_books import FIRST


def _product_rows(rows, key, products):
    indexed = {pd.Timestamp(row[key]): row for row in rows}
    if len(rows) != len(products) or set(indexed) != set(products):
        raise ValueError(f"Incomplete or duplicate product grid on {products[0].date()}")
    return [indexed[t] for t in products]


def _team_positions(data, products, spreads):
    receipts = data["receipts"]
    if data["unsubmitted"]:
        book = data["book"]
        if receipts or book["revision"] or book["orders"]:
            raise ValueError("Unsubmitted-round evidence conflicts with released team activity")
        positions, cash = np.zeros(24), np.zeros(24)
    elif data.get("book"):
        book = data["book"]
        positions, cash = np.zeros(24), np.zeros(24)
        for order in book["orders"]:
            index = products.get_loc(pd.Timestamp(order["delivery_utc"]))
            if not order["pnl_available"] or order["pnl_eur"] is None:
                raise ValueError("An order has no final PnL")
            positions[index] += (1 if order["side"] == "buy" else -1) * abs(order["energy_mwh"])
            cash[index] += order["pnl_eur"]
        if abs(cash.sum() - book["score"]["pnl_eur"]) > 0.005:
            raise ValueError("Filled orders do not reproduce the final round score")
    else:
        rows = _product_rows(receipts, "delivery_start", products)
        if any(not r["pnl_available"] for r in rows):
            raise ValueError("Incomplete team receipts")
        positions = np.array([r["net_energy_mwh"] for r in rows], dtype=float)
        cash = np.array([r["pnl_eur"] for r in rows], dtype=float)
    if not np.allclose(positions * spreads, cash, atol=0.005, rtol=0):
        raise ValueError(f"Hourly team PnL parity failed on {products[0].date()}")
    for row in receipts:
        if row["pnl_available"]:
            i = products.get_loc(pd.Timestamp(row["delivery_start"]))
            if abs(cash[i] - row["pnl_eur"]) > 0.005 or abs(positions[i] - row["net_energy_mwh"]) > 1e-6:
                raise ValueError("Partial receipt conflicts with the final filled book")
    return positions


class Round2Official(LiveMarketProblem):
    name = "round2_official"

    def load_split(self, zone):
        if zone != "dev":
            raise ValueError("Official round 2 replay is dev only")
        root = Path(os.environ.get("SF_ROUND2_OFFICIAL", harness_home() / "data/market_index/r2-official-20260828"))
        manifest = json.loads((root / "manifest.json").read_bytes())
        if manifest["start"] != FIRST.isoformat():
            raise ValueError("Expected a cold start at round 2")
        days = pd.date_range(manifest["start"], manifest["stop"], inclusive="left", tz="UTC")
        if not len(days):
            raise ValueError("Empty delivery window")
        daily, briefs, versions = [], [], []
        for day in days:
            data = json.loads(gzip.decompress((root / f"{day.date()}.json.gz").read_bytes()))
            raw, release = data["brief"], data["release"]
            if (data["revision"] != manifest["history_revision"] or data["game"] != manifest["game"]
                    or raw["delivery_day"] != str(day.date()) or release["delivery_day"] != raw["delivery_day"]
                    or raw.get("voided_by") or release["voided_by"] or not release["source_round_id"]
                    or not release["available"] or not release["complete"]):
                raise ValueError(f"Invalid opening or settlement for {day.date()}")
            products = pd.DatetimeIndex(pd.to_datetime(raw["products"], utc=True))
            if not products.equals(pd.date_range(day, periods=24, freq="h")):
                raise ValueError(f"Unexpected hourly grid on {day.date()}")
            market = _product_rows(data["market"], "delivery_start", products)
            outlook = _product_rows(raw["outlook"], "delivery_utc", products)
            if not all(r["realised_available"] for r in market):
                raise ValueError("Unsettled hour")
            ends = pd.DatetimeIndex([r["delivery_end"] for r in market])
            if not ends.equals(products + pd.Timedelta(hours=1)):
                raise ValueError("Unexpected product duration")
            price = np.array([r["day_ahead_price_eur_mwh"] for r in market], dtype=float)
            settlement = np.array([r["settlement_price_eur_mwh"] for r in market], dtype=float)
            spread = np.array([r["spread_eur_mwh"] for r in market], dtype=float)
            if not np.isfinite([price, settlement, spread]).all() or not np.allclose(spread, settlement - price):
                raise ValueError(f"Settled market parity failed on {day.date()}")
            limits = raw["order_constraints"]
            lower, upper = limits["price_floor_eur_mwh"], limits["price_cap_eur_mwh"]
            if not ((price >= lower) & (price <= upper)).all():
                raise ValueError("DA outside recorded bounds")
            energy = _team_positions(data, products, spread)
            brief = {"delivery_day": raw["delivery_day"], "products": list(products.to_pydatetime()),
                     "simulated_gate_at": raw["simulated_gate_at"], "outlook": outlook, "order_constraints": limits}
            if pd.Timestamp(brief["simulated_gate_at"]) >= day:
                raise ValueError("Gate must precede first delivery")
            briefs.append(brief)
            versions.append((data["team"], release["source_round_id"], release["data_version"],
                             sha256(json.dumps(raw, sort_keys=True).encode()).hexdigest()))
            daily.append(pd.DataFrame({
                "delivery_utc": products, "end": ends, PRICE: price, SETTLEMENT: settlement, "spread": spread,
                "buy_cap": limits["max_buy_mw_per_product"], "sell_cap": limits["max_sell_mw_per_product"],
                "price_floor": lower, "price_cap": upper, "team_mwh": energy,
            }))
        frame = pd.concat(daily, ignore_index=True)
        tape = frame[["delivery_utc", PRICE, "spread"]].rename(columns={PRICE: "da"})
        ends = pd.DatetimeIndex(frame.pop("end"))
        frame.drop(columns=["spread"], inplace=True)
        gates = [None] * len(frame)
        for i, brief in enumerate(briefs):
            # The organizer releases realised prices at product end, using the simulated market clock.
            cutoff = ends.searchsorted(pd.Timestamp(brief["simulated_gate_at"]), side="right")
            gates[24 * i] = Gate(brief, tape.iloc[:cutoff])
        frame["gate"] = gates
        frame["earlier_openings"] = [()] * len(frame)
        self.snapshot = {"manifest": manifest, "versions": versions,
                         "positions": sha256(frame.team_mwh.to_numpy(float).tobytes()).hexdigest()}
        warm = frame[["delivery_utc", "gate"]].iloc[:0]
        return DatasetSplit(zone, warm, frame, SETTLEMENT, time_col="delivery_utc",
                            feature_cols=[*GATE_FEATURES, "earlier_openings"])
