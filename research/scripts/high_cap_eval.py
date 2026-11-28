"""Dev replay around the accepted 60 MW book on released live curves."""

from __future__ import annotations

from collections import defaultdict
from functools import cache
from hashlib import sha256
import json
import os
from pathlib import Path

import numpy as np
import pandas as pd

from bot._v2_backtest import clear_book
from bot.features import DA_WEIGHTS, PROVIDERS, forecast_runs_hourly
from bot.impact import REALISED_K_IMBALANCE
from sf_harness import cli
from sf_harness.core import DatasetSplit, EvaluationOutput, compute_data_fingerprint, harness_home
from sf_harness.problems.market import DA, LIMITS, MAX_ORDERS_PER_SIDE, OUTLOOK, TARGET, TIME

PROBLEM = "market_high_cap_fresh"
REPLAY_START = pd.Timestamp("2025-09-04", tz="UTC")
TEST_START = pd.Timestamp("2025-09-19", tz="UTC")
SLOTS = MAX_ORDERS_PER_SIDE * 2
SPREAD = "spread_eur_mwh"
FEATURES = [*OUTLOOK, *LIMITS, "gate_utc", "prior_morning_spread", "wind_rev", "accepted"]
DEFAULT_SNAPSHOT = "high-cap-risk-through-2025-09-26.json"


def book_array(frame):
    return np.stack(frame["accepted"].to_numpy()).copy()


class AcceptedBook:
    name = "high_cap_accepted_book"
    DEFAULTS = {}

    def fit_predict(self, split, params):
        return book_array(split.test_df)


def _snapshot():
    return Path(os.environ.get("SF_HIGH_CAP_SNAPSHOT") or
                harness_home() / "data/market_index" / DEFAULT_SNAPSHOT)


def _orders(values):
    return [("buy" if mw > 0 else "sell", price, abs(mw)) for price, mw in values if mw != 0]


def _market_arrays(product):
    return tuple(np.array(product[k], dtype=float) for k in
                 ("price_eur_mwh", "cumulative_supply_mw", "cumulative_demand_mw"))


def _net(orders, fills):
    return sum(mw if order[0] == "buy" else -mw for order, mw in zip(orders, fills))


def _subtract_book(product, orders):
    price, supply, demand = _market_arrays(product)
    for side, limit, volume in orders:
        if side == "buy":
            demand -= volume * (price <= limit)
        else:
            supply -= volume * (price >= limit)
    # The original order prices may leave empty levels after subtraction.
    keep = np.r_[True, np.diff(supply) != 0] | np.r_[np.diff(demand) != 0, True]
    return price[keep], supply[keep], demand[keep]


def _wind_revisions(feed, gate):
    values = pd.DataFrame(feed["rows"])
    wind = values.loc[values["technology"].eq("wind")].copy()
    for column in ("create_date_utc", "value_date_utc"):
        wind[column] = pd.to_datetime(wind[column], utc=True)
    hourly = forecast_runs_hourly(wind.loc[wind["create_date_utc"].le(gate)])
    return sum(weight * (hourly[f"wind_{provider}_l1"] - hourly[f"wind_{provider}_l9"])
               for provider, weight in zip(PROVIDERS, DA_WEIGHTS["wind"], strict=True))


@cache
def _panel(path):
    payload = path.read_bytes()
    data = json.loads(payload)
    market = pd.DataFrame(data["market"]).rename(
        columns={"delivery_start": TIME, "settlement_price_eur_mwh": TARGET}
    )
    market[TIME] = pd.to_datetime(market[TIME], utc=True)
    market = market.set_index(TIME).sort_index()
    outlook = pd.DataFrame(data["outlook"])
    outlook[TIME] = pd.to_datetime(outlook[TIME], utc=True)
    outlook = outlook.set_index(TIME)
    own = pd.DataFrame(data["own_results"]).rename(columns={"delivery_start": TIME})
    own[TIME] = pd.to_datetime(own[TIME], utc=True)
    own = own.set_index(TIME)
    hours = market.join(outlook[list(OUTLOOK)], validate="one_to_one").join(
        own[["net_energy_mwh", "pnl_eur", "pnl_available"]], validate="one_to_one"
    )
    morning = market.loc[market.index.hour < 12].groupby(market.index[market.index.hour < 12].normalize())[SPREAD].mean()
    pieces = []
    for day, captured in sorted(data["own_books"].items()):
        stamp = pd.Timestamp(day, tz="UTC")
        rows = hours.loc[hours.index.normalize() == stamp].copy()
        if len(rows) != 24 or not rows["realised_available"].all() or not rows["pnl_available"].all():
            if stamp >= REPLAY_START:
                raise ValueError(f"Incomplete settled product data for {day}")
            continue
        brief = data["briefs"].get(day)
        if stamp >= REPLAY_START and brief is None:
            raise ValueError(f"Missing brief for {day}")
        gate = pd.Timestamp(brief["simulated_gate_at"]) if brief else stamp - pd.Timedelta(hours=12)
        constraints = brief["order_constraints"] if brief else dict(zip(LIMITS, [60., 60., 10, -500., 1200.]))
        rows = rows.assign(gate_utc=gate, **constraints)
        rows["prior_morning_spread"] = morning.at[gate.normalize()]
        revisions = _wind_revisions(data["forecasts"][day], gate)
        rows["wind_rev"] = revisions.reindex(rows.index)
        if rows[["wind_rev", "prior_morning_spread"]].isna().any().any():
            raise ValueError(f"Missing pre-gate forecast vintage or settled morning for {day}")

        grouped = defaultdict(list)
        for order in captured["orders"]:
            signed = order["volume_mw"] if order["side"] == "buy" else -order["volume_mw"]
            grouped[pd.Timestamp(order["delivery_utc"])].append((order["price_eur_mwh"], signed))
        books = np.zeros((24, SLOTS, 2))
        for i, product in enumerate(rows.index):
            for j, order in enumerate(grouped[product]):
                books[i, j] = order
        rows["accepted"] = list(books)
        np.testing.assert_allclose(rows["net_energy_mwh"] * rows[SPREAD], rows["pnl_eur"], rtol=0, atol=.01)

        if stamp >= REPLAY_START:
            executed = data["executions"][day]
            curves = data["curves"][day]
            if executed["round_id"] != captured["round_id"] or executed["revision"] != captured["revision"]:
                raise ValueError(f"Accepted revision and execution differ for {day}")
            if not executed["score"]["pnl_complete"] or not curves["days"][0]["available"]:
                raise ValueError(f"Unreleased executions or curves for {day}")
            np.testing.assert_allclose(executed["score"]["pnl_eur"], rows["pnl_eur"].sum(), rtol=0, atol=.01)
            by_product = {pd.Timestamp(p["delivery_start"]): p for p in curves["products"]}
            replays = []
            for (product, row), book in zip(rows.iterrows(), books):
                original = _orders(book)
                curve = _subtract_book(by_product[product], original)
                _, clearing, fills = clear_book(*curve, original)
                filled = _net(original, fills)
                np.testing.assert_allclose(clearing, row[DA], rtol=0, atol=.00011)
                np.testing.assert_allclose(filled, row["net_energy_mwh"], rtol=0, atol=.0011)
                replays.append((curve, clearing, filled))
            rows["auction_replay"] = replays
        pieces.append(rows)
    panel = pd.concat(pieces).reset_index()
    test = panel.loc[panel[TIME].ge(REPLAY_START), TIME].dt.normalize()
    expected = pd.date_range(REPLAY_START, pd.Timestamp(data["released_end"], tz="UTC"), inclusive="left")
    if not test.drop_duplicates().reset_index(drop=True).equals(pd.Series(expected, name=TIME)):
        raise ValueError("The snapshot has a date gap in the dev window")
    return panel, sha256(payload).hexdigest()


def hourly_score(frame, orders):
    """Return hourly PnL and signed fill after re-clearing, anchored to observed execution."""
    pnl = frame["pnl_eur"].to_numpy(copy=True)
    net = frame["net_energy_mwh"].to_numpy(copy=True)
    accepted = book_array(frame)
    changed = np.any(orders != accepted, axis=(1, 2))
    if not changed.any():
        return pnl, net
    for i in np.flatnonzero(changed):
        row = frame.iloc[i]
        curve, original_clearing, original_net = row["auction_replay"]
        new_orders = _orders(orders[i])
        _, clearing, fills = clear_book(*curve, new_orders)
        new_net = _net(new_orders, fills)
        net_change = new_net - original_net
        net[i] = new_net
        spread = row[SPREAD] - (clearing - original_clearing) - REALISED_K_IMBALANCE * net_change
        pnl[i] = new_net * spread
    return pnl, net


class HighCapProblem:
    name = PROBLEM
    metric_name = "daily_PnL"
    higher_is_better = True
    risk_penalty = 0.0

    def load_split(self, zone):
        if zone != "dev":
            raise ValueError("This replay uses only released dev data")
        frame, _ = _panel(_snapshot())
        test = frame[TIME].ge(TEST_START)
        test_rows = frame.loc[test].reset_index(drop=True)
        if test_rows.empty or not test_rows[list(LIMITS[:3])].eq([60, 60, 10]).all().all():
            raise ValueError("Fresh replay requires complete 60 MW, ten-order rounds")
        return DatasetSplit(zone, frame.loc[~test].reset_index(drop=True),
                            test_rows, SPREAD, TIME, FEATURES.copy(), 24)

    def score(self, split, prediction):
        frame = split.test_df
        if prediction.shape != (len(frame), SLOTS, 2) or not np.isfinite(prediction).all():
            raise ValueError("Expected finite [hour, order slot, (price, signed MW)]")
        price, mw = prediction[..., 0], prediction[..., 1]
        buy, sell = mw > 0, mw < 0
        if (
            ((buy | sell) & ((price < frame[LIMITS[3]].to_numpy()[:, None]) |
                             (price > frame[LIMITS[4]].to_numpy()[:, None]))).any()
            or (buy.sum(axis=1) > frame[LIMITS[2]]).any()
            or (sell.sum(axis=1) > frame[LIMITS[2]]).any()
            or (mw.clip(min=0).sum(axis=1) > frame[LIMITS[0]] + 1e-8).any()
            or ((-mw).clip(min=0).sum(axis=1) > frame[LIMITS[1]] + 1e-8).any()
        ):
            raise ValueError("The prediction exceeds market order constraints")
        pnl, net = hourly_score(frame, prediction)
        spread = frame[SPREAD].to_numpy().reshape(-1, 24)
        day_pnl = pnl.reshape(-1, 24).sum(axis=1)
        days = frame[TIME].iloc[::24].dt.date.astype(str).to_list()
        direction = spread.sum(axis=1)
        imbalance = np.divide(direction, np.abs(spread).sum(axis=1),
                              out=np.zeros_like(direction), where=np.abs(spread).sum(axis=1) > 0)
        regimes = np.select([imbalance > .35, imbalance < -.35], ["up", "down"], default="mixed")
        reversal = np.sign(direction) != np.sign(frame["prior_morning_spread"].to_numpy()[::24])
        _, source = _panel(_snapshot())
        fp = compute_data_fingerprint(self.name, split.zone, days, None,
                                      {"snapshot": source, "realised_k": REALISED_K_IMBALANCE,
                                       "wind_revision": "hourly_da_weighted_l1_minus_l9"})
        actual = frame["net_energy_mwh"].to_numpy()
        incremental_mw = np.abs(net - actual)
        adjusted_signed_delta = (net - actual) * frame[SPREAD].to_numpy()
        extra = {
            "total_PnL": pnl.sum(), "filled_MWh": np.abs(net).sum(),
            "changed_hours": np.any(prediction != book_array(frame), axis=(1, 2)).sum(),
            "continuation_PnL": day_pnl[~reversal].sum(), "reversal_PnL": day_pnl[reversal].sum(),
            "continuation_days": (~reversal).sum(), "reversal_days": reversal.sum(),
            "broad_PnL": day_pnl[regimes != "mixed"].sum(), "mixed_PnL": day_pnl[regimes == "mixed"].sum(),
            "favorable_fill_change_MWh": incremental_mw[adjusted_signed_delta > 0].sum(),
            "adverse_fill_change_MWh": incremental_mw[adjusted_signed_delta < 0].sum(),
            "wrong_side_filled_MWh": np.abs(net[net * frame[SPREAD].to_numpy() < 0]).sum(),
        }
        return EvaluationOutput(self.metric_name, True, days, day_pnl, fp,
                                regimes=regimes.tolist(), extra_metrics=extra)


def main(argv=None):
    original_list, original_problem = cli.list_problems, cli.get_problem
    try:
        cli.list_problems = lambda: [*original_list(), PROBLEM]
        cli.get_problem = lambda name: HighCapProblem() if name == PROBLEM else original_problem(name)
        return cli.main(argv)
    finally:
        cli.list_problems, cli.get_problem = original_list, original_problem


if __name__ == "__main__":
    raise SystemExit(main())
