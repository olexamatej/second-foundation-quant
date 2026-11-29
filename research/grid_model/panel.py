"""Join pinned opening briefs and organizer releases for the component replay."""

import gzip
import json
from pathlib import Path

import numpy as np
import pandas as pd

from research.grid_model.curve_features import attach_curve_forecasts
from sf_harness.problems.round2_official import _product_rows, _team_positions


GAME = "652d07ba-9d1d-4f63-80e6-b2dd3c6cd9de"
START = "2025-07-31"
STOP = "2026-08-28"
HOUR = pd.Timedelta(hours=1)
NUCLEAR_CEILING = 20
COMMODITIES = ("gas", "coal", "co2")
TRUTH_COLUMNS = ("solar_mw", "wind_mw", "demand_mw", "thermal_available_mw")
OUTLOOK_COLUMNS = (
    *(f"{source}_forecaster_{i}" for source in ("load", "solar", "wind") for i in range(1, 5)),
    "solar_installed_mw", "wind_installed_mw", "thermal_announced_mw",
)
FUEL_BY_UNIT_PREFIX = {"COA": "coal", "LIG": "coal", "CCG": "gas", "OCG": "gas"}
OUTAGE_COLUMNS = ("nuclear_outage_mw", "other_outage_mw", "coal_outage_mw", "gas_outage_mw")


def _read(path):
    with gzip.open(path, "rt", encoding="utf-8") as source:
        return json.load(source)


def _feed(feeds, day, label):
    path = feeds / f"{day.date()}-{label}.json.gz"
    payload = _read(path)
    if payload["game_id"] != GAME or payload.get("history_revision", 0) != 0:
        raise ValueError(f"Unexpected game or history revision in {path}")
    return payload


def _products(day):
    return pd.date_range(day, periods=24, freq="h", name="delivery_utc")


def _released_day(rows, day, *, complete=False):
    matches = [row for row in rows if row["delivery_day"] == str(day.date())]
    if len(matches) != 1:
        raise ValueError(f"Missing or duplicate release for {day.date()}")
    row = matches[0]
    if row.get("voided_by") or not row["available"] or not row["source_round_id"]:
        raise ValueError(f"Unavailable release on {day.date()}")
    if complete and not row["complete"]:
        raise ValueError(f"Incomplete settlement release on {day.date()}")
    return row


def _hourly_rows(rows, products):
    ordered = _product_rows(rows, "delivery_start", products)
    ends = pd.DatetimeIndex(pd.to_datetime([row["delivery_end"] for row in ordered], utc=True))
    if not ends.equals(products + HOUR):
        raise ValueError(f"Wrong product duration on {products[0].date()}")
    return ordered


def _curve_arrays(payload, products):
    curves = []
    for row in _hourly_rows(payload["products"], products):
        price = np.asarray(row["price_eur_mwh"], dtype=float)
        supply = np.asarray(row["cumulative_supply_mw"], dtype=float)
        demand = np.asarray(row["cumulative_demand_mw"], dtype=float)
        if not len(price) or not price.shape == supply.shape == demand.shape:
            raise ValueError(f"Invalid curve dimensions at {row['delivery_start']}")
        if not np.isfinite([price, supply, demand]).all():
            raise ValueError(f"Nonfinite curve at {row['delivery_start']}")

        order = np.argsort(price, kind="stable")
        price, supply, demand = price[order], supply[order], demand[order]
        if (np.diff(supply) < 0).any() or (np.diff(demand) > 0).any():
            raise ValueError(f"Nonmonotone curve at {row['delivery_start']}")
        # Distinct raw step prices can coincide at the API's display precision.
        changes = np.diff(price) != 0
        first = np.r_[True, changes]
        last = np.r_[changes, True]
        curves.append((price[first], supply[last], demand[first]))
    return curves


def curves_for_day(feeds: Path, day):
    """Return (price, cumulative supply, cumulative demand) in UTC product order."""
    day = pd.to_datetime(day, utc=True).normalize()
    payload = _feed(feeds, day, "curves")
    _released_day(payload["days"], day)
    return _curve_arrays(payload, _products(day))


def _opening_and_settlement(data, day, products):
    brief = data["brief"]
    release = _released_day([data["release"]], day, complete=True)
    if (data["game"] != GAME or data["revision"] != 0 or brief.get("voided_by")
            or brief["delivery_day"] != str(day.date())):
        raise ValueError(f"Invalid opening or revision on {day.date()}")
    opening_products = pd.DatetimeIndex(pd.to_datetime(brief["products"], utc=True))
    if not opening_products.equals(products):
        raise ValueError(f"Unexpected opening product grid on {day.date()}")
    gate = pd.to_datetime(brief["simulated_gate_at"], utc=True)
    if pd.isna(gate) or gate >= day:
        raise ValueError(f"Expected the gate to precede delivery on {day.date()}")

    market = _hourly_rows(data["market"], products)
    if not all(row["realised_available"] for row in market):
        raise ValueError(f"Unsettled product on {day.date()}")
    price = np.array([row["day_ahead_price_eur_mwh"] for row in market], dtype=float)
    settlement = np.array([row["settlement_price_eur_mwh"] for row in market], dtype=float)
    spread = np.array([row["spread_eur_mwh"] for row in market], dtype=float)
    if not np.isfinite([price, settlement, spread]).all() or not np.allclose(spread, settlement - price):
        raise ValueError(f"Settlement spread differs from official price difference on {day.date()}")

    outlook = _product_rows(brief["outlook"], "delivery_utc", products)
    frame = pd.DataFrame(outlook, index=products).reindex(columns=OUTLOOK_COLUMNS)
    frame = frame.apply(pd.to_numeric)
    frame["gate_utc"] = gate
    limits = brief["order_constraints"]
    frame["buy_cap"] = float(limits["max_buy_mw_per_product"])
    frame["sell_cap"] = float(limits["max_sell_mw_per_product"])
    frame["price_floor"] = float(limits["price_floor_eur_mwh"])
    frame["price_cap"] = float(limits["price_cap_eur_mwh"])
    if not ((frame["price_floor"] <= price) & (price <= frame["price_cap"])).all():
        raise ValueError(f"Day-ahead price outside recorded bounds on {day.date()}")
    frame["da"] = price
    frame["settlement"] = settlement
    frame["team_mwh"] = _team_positions(data, products, spread)
    return frame, release["source_round_id"]


def _latest_quotes(quotes, day, gate):
    eligible = quotes.loc[(quotes["delivery_date"] == day) & (quotes["trade_date"] <= gate)]
    latest = eligible.sort_values("trade_date", kind="stable").drop_duplicates("commodity", keep="last")
    return latest.set_index("commodity")["price"].reindex(COMMODITIES).astype(float)


def _notice_mw(notices, day, gate):
    known = notices.loc[notices["published_utc"] <= gate]
    revised = known.sort_values(["version", "published_utc"])
    current = revised.drop_duplicates("event_id", keep="last")
    hours = np.arange(24, dtype=float)
    outages = {column: np.zeros(24) for column in OUTAGE_COLUMNS}
    for row in current.itertuples(index=False):
        # Select the revision first. A newly moved interval can remove an outage.
        start = (row.start_utc - day) / HOUR
        end = (row.end_utc - day) / HOUR
        overlap = np.maximum(0.0, np.minimum(hours + 1, end) - np.maximum(hours, start))
        unavailable = overlap * row.unavailable_mw
        prefix = str(row.unit_id).upper()[:3]
        if prefix == "NUC":
            outages["nuclear_outage_mw"] += unavailable
        else:
            outages["other_outage_mw"] += unavailable
            fuel = FUEL_BY_UNIT_PREFIX.get(prefix)
            if fuel is not None:
                outages[f"{fuel}_outage_mw"] += unavailable
    return pd.DataFrame(outages, index=_products(day))


def _attach_truth(frame, rows):
    ordered = _hourly_rows(rows, frame.index)
    if not all(row["realised_available"] for row in ordered):
        raise ValueError(f"Missing realised fundamentals on {frame.index[0].date()}")
    truth = pd.DataFrame(ordered, index=frame.index).loc[:, list(TRUTH_COLUMNS)].astype(float)
    if not np.isfinite(truth.to_numpy()).all():
        raise ValueError(f"Nonfinite realised fundamentals on {frame.index[0].date()}")
    frame[list(TRUTH_COLUMNS)] = truth


def _attach_curve_targets(frame, curves):
    # The low-positive band contains the major nuclear cluster seen near 8–10
    # EUR/MWh in the opening sample. It retains team offers in the same band.
    targets = []
    for (price, supply, demand), row in zip(curves, frame.itertuples(), strict=True):
        asks = np.diff(supply, prepend=0.0)
        bids = -np.diff(demand, append=0.0)
        nuclear15, nuclear, nuclear25 = (
            asks[(price > 0) & (price <= limit)].sum() for limit in (15, NUCLEAR_CEILING, 25)
        )
        other = row.thermal_available_mw - nuclear
        # Match the price precision of the released curve at the clearing step.
        da = round(row.da, 4)
        fossil = asks[(price > NUCLEAR_CEILING) & (price <= da)].sum()
        flexible = bids[(price > da) & (price > row.price_floor) & (price < row.price_cap)].sum()
        targets.append((nuclear, nuclear15, nuclear25, other if other >= 0 else np.nan,
                        nuclear > row.thermal_available_mw, fossil, flexible))
    columns = [
        "nuclear_offer_mw", "nuclear_offer15_mw", "nuclear_offer25_mw", "other_thermal_mw",
        "nuclear_offer_oob", "fossil_cleared_mw", "flex_cleared_mw",
    ]
    frame[columns] = pd.DataFrame(targets, index=frame.index, columns=columns)


def _dated_rows(payload, columns, time_columns):
    rows = pd.DataFrame(payload["rows"], columns=columns)
    for column in time_columns:
        rows[column] = pd.to_datetime(rows[column], utc=True, format="mixed")
    return rows


def load_panel(official: Path, feeds: Path) -> pd.DataFrame:
    """Return the pinned official hourly panel with gate features and separate outcomes.

    Fuel and outage inputs use only records issued by each opening's gate. The
    nuclear band is a gross offer proxy. Fossil and flexible demand diagnostics
    track volumes in the money and include participant orders and marginal offers.
    """
    manifest = json.loads((official / "manifest.json").read_text(encoding="utf-8"))
    pinned = {"game": GAME, "history_revision": 0, "start": START, "stop": STOP}
    if any(manifest.get(key) != value for key, value in pinned.items()):
        raise ValueError("Expected the original pinned market replay")
    days = pd.date_range(START, STOP, inclusive="left", tz="UTC")
    daily = []
    all_curves = []
    for chunk_start in range(0, len(days), 3):
        chunk = days[chunk_start:chunk_start + 3]
        truth = _feed(feeds, chunk[0], "truth")
        truth_by_day = {day: [] for day in chunk}
        for row in truth["realised_fundamentals"]:
            delivery = pd.to_datetime(row["delivery_start"], utc=True)
            truth_by_day[delivery.normalize()].append(row)
        quotes = _dated_rows(_feed(feeds, chunk[0], "quotes"),
                             ["commodity", "trade_date", "delivery_date", "price"],
                             ["trade_date", "delivery_date"])
        notices = _dated_rows(_feed(feeds, chunk[0], "notices"),
                              ["event_id", "unit_id", "version", "published_utc", "start_utc", "end_utc",
                               "unavailable_mw"],
                              ["published_utc", "start_utc", "end_utc"])
        notices["version"] = pd.to_numeric(notices["version"])
        notices["unavailable_mw"] = pd.to_numeric(notices["unavailable_mw"])

        for day in chunk:
            data = _read(official / f"{day.date()}.json.gz")
            products = _products(day)
            frame, round_id = _opening_and_settlement(data, day, products)
            truth_day = _released_day(truth["days"], day, complete=True)
            curve_payload = _feed(feeds, day, "curves")
            curve_day = _released_day(curve_payload["days"], day)
            if {truth_day["source_round_id"], curve_day["source_round_id"]} != {round_id}:
                raise ValueError(f"Supplemental feed differs from the official round on {day.date()}")

            gate = frame["gate_utc"].iat[0]
            for commodity, price in _latest_quotes(quotes, day, gate).items():
                frame[commodity] = price
            frame = frame.join(_notice_mw(notices, day, gate))
            _attach_truth(frame, truth_by_day[day])
            curves = _curve_arrays(curve_payload, products)
            _attach_curve_targets(frame, curves)
            all_curves.extend(curves)
            daily.append(frame)
    return attach_curve_forecasts(pd.concat(daily, verify_integrity=True), all_curves)
