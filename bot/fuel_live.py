"""Gate-time fuel pricing and settled shadow-fill selection for the live bot."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from bot import _v1_core as v1, _v2_core as v2, strategy_v2

FUELS = ("gas", "coal", "co2")
WINDOW = pd.Timedelta(days=28)
MIN_DAYS = 7
DAY = pd.Timedelta(days=1)
STATE = Path(__file__).resolve().parents[1] / "runs/live/fuel_anchor.json"


def fuel_costs(quotes):
    gas, coal, carbon = quotes.T
    gas_cost = gas / 0.55 + 0.37 * carbon
    coal_cost = coal / 0.40 + 0.85 * carbon
    return np.column_stack((np.minimum(gas_cost, coal_cost), np.abs(gas_cost - coal_cost)))


@lru_cache(maxsize=4)
def fitted(cutoff):
    training = v2.training_arrays()
    times = training["t"]
    fuels = v2.history_frame().reindex(pd.to_datetime(times, utc=True))
    costs = fuel_costs(fuels[[f"{fuel}_px" for fuel in FUELS]].to_numpy())
    features = np.column_stack((training["F"], costs))
    eligible = (times < cutoff) & np.isfinite(features).all(axis=1)
    return v1.ridge_fit(features[eligible], training["d"][eligible], strategy_v2.LAM)


def warm():
    fitted(int(v2.training_arrays()["t"].max()) + 1)


def quote_values(rows, day, gate):
    latest = {}
    for row in rows:
        fuel = row["commodity"]
        if fuel not in FUELS or pd.to_datetime(row["delivery_date"], utc=True) != day:
            continue
        issued = pd.to_datetime(row["trade_date"], utc=True)
        price = float(row["price"])
        if issued <= gate and np.isfinite(price) and (fuel not in latest or issued > latest[fuel][0]):
            latest[fuel] = issued, price
    if len(latest) != len(FUELS):
        return None
    return np.array([latest[fuel][1] for fuel in FUELS])


def forecast(brief, spreads, quotes, gate):
    day = strategy_v2.day_frame(brief, spreads)
    if day is None:
        raise ValueError("incomplete outlook")
    data = v2.training_arrays()
    cols = v1.features(day, v1.providers(day.columns)).reindex(columns=data["F_names"]).to_numpy()
    costs = np.broadcast_to(fuel_costs(quotes[None, :]), (len(cols), 2))
    features = np.column_stack((cols, costs))
    if not np.isfinite(features).all():
        raise ValueError("non-finite fuel features")
    cutoff = min(gate.value, int(data["t"].max()) + 1)
    return pd.Series(v1.ridge_predict(fitted(cutoff), features), index=day["delivery_utc"])


def read_state(game):
    try:
        stored = json.loads(STATE.read_text())
    except FileNotFoundError:
        return {}
    return stored["days"] if stored.get("game") == game else {}


def write_state(game, days):
    STATE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps({"game": game, "days": days}, separators=(",", ":")) + "\n")
    tmp.replace(STATE)


def settled_edge(records, spreads, day, gate):
    from bot.backtest import settle

    recent = spreads[["delivery_utc", "da", "spread"]].dropna().copy()
    recent["delivery_utc"] = pd.to_datetime(recent["delivery_utc"], utc=True)
    recent = recent[recent["delivery_utc"].between(day - WINDOW, gate, inclusive="left")]
    recent = recent.drop_duplicates("delivery_utc", keep="last").set_index("delivery_utc")
    pnl = dict.fromkeys(("buy", "sell"), 0.0)
    count = 0
    for key, orders in records.items():
        p = pd.Timestamp(key, tz="UTC")
        if p < day - WINDOW or p + DAY > gate:
            continue
        hours = pd.date_range(p, periods=24, freq="h")
        outcomes = recent.reindex(hours)
        if outcomes.isna().any().any():
            continue
        count += 1
        for hour, side, volume, old_limit, new_limit in orders:
            da, spread = outcomes.iloc[hour]
            _, old_pnl = settle(side, old_limit, volume, da, da + spread)
            _, new_pnl = settle(side, new_limit, volume, da, da + spread)
            pnl[side] += new_pnl - old_pnl
    return count, pnl


def apply(brief, spreads, pred, base, book):
    """Record both books at the gate and select the anchor using only settled days."""
    status = brief["_fuel_status"]
    if not brief.get("_fuel_quotes"):
        status["mode"] = "missing_quotes"
        return base
    try:
        gate = strategy_v2._gate(brief)
        day = pd.to_datetime(min(brief["products"]), utc=True).floor("D")
        quotes = quote_values(brief["_fuel_quotes"], day, gate)
        if quotes is None:
            status["mode"] = "missing_quotes"
            return base
        game = brief["_fuel_game"]
        prices = forecast(brief, spreads, quotes, gate)
        d_hat = prices.reindex(pd.to_datetime(pred["delivery_utc"], utc=True)).to_numpy()
        if not np.isfinite(d_hat).all():
            raise ValueError("forecast does not cover the order book")
        variant = book(brief, pred.assign(d_hat=d_hat), 0.0)
        records = read_state(game)
        count, pnl = settled_edge(records, spreads, day, gate)
        use = {side: count >= MIN_DAYS and edge > 0 for side, edge in pnl.items()}
        records = {key: val for key, val in records.items() if key >= (day - WINDOW).date().isoformat()}
        changed = []
        orders = []
        for old, new in zip(base, variant, strict=True):
            keys = ("delivery_utc", "side", "volume_mw")
            if any(old[key] != new[key] for key in keys):
                raise ValueError("fuel anchor changed side or volume")
            if old["price_eur_mwh"] != new["price_eur_mwh"]:
                stamp = pd.to_datetime(old["delivery_utc"], utc=True)
                changed.append([stamp.hour, old["side"], old["volume_mw"], old["price_eur_mwh"], new["price_eur_mwh"]])
            orders.append(new if use[old["side"]] else old)
        records[day.date().isoformat()] = changed
        write_state(game, records)
        status.update(
            mode="active" if any(use.values()) else ("warming" if count < MIN_DAYS else "baseline"),
            settled_days=count, sides=[side for side, on in use.items() if on],
            shadow_edge={side: round(edge / max(count, 1), 2) for side, edge in pnl.items()},
        )
        return orders
    except Exception as error:
        status.update(mode="fallback", reason=type(error).__name__)
        return base
