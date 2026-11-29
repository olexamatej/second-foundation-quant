"""Three-day daylight solar bias expressed through an auction-feasible book."""

import numpy as np
import pandas as pd

from bot.features import DA_WEIGHTS
from research.grid_model.trading import _COUNT
from research.summer_solar.forecast import FORECASTS, TARGET


def volume_signal(frame, bias=True, anomaly=False):
    solar = pd.Series(frame[FORECASTS].to_numpy(float) @ DA_WEIGHTS["solar"], index=frame.index)
    daylight = solar.index.hour.isin(range(8, 16))
    dates = solar.index.normalize()
    mids = dates[daylight]
    error = (frame[TARGET] - solar).loc[daylight].groupby(mids).agg(["mean", "count"])
    days = pd.date_range(dates[0], dates[-1], freq="D")
    mature_bias = error["mean"].where(error["count"] == 8).reindex(days).rolling(3).mean().shift(2)
    peak = solar.loc[daylight].groupby(mids).max().reindex(dates).to_numpy()
    shape = solar.to_numpy() / np.maximum(peak, 300)
    active = (solar.to_numpy() >= 300) & dates.month.isin(range(4, 10))
    bias_mw = np.where(active, np.nan_to_num(np.clip(-0.012 * mature_bias.reindex(dates).to_numpy()
                                                   * shape, -60, 60)), 0.0) if bias else np.zeros(len(frame))
    if not anomaly:
        return bias_mw
    profile = solar.groupby([dates, solar.index.hour]).mean().unstack().reindex(days)
    lagged = profile.rolling(21, min_periods=7)
    mean = lagged.mean().shift(1)
    bright = lagged.quantile(0.9).shift(1) > 1000
    departures = (profile - mean).where(bright, 0.0).stack().reindex(
        pd.MultiIndex.from_arrays([dates, solar.index.hour])).fillna(0.0).to_numpy()
    summer = dates.month.isin(range(4, 10))
    return np.clip(bias_mw + np.where(summer, np.clip(-0.008 * departures, -50, 50), 0.0), -100, 100)


class BiasOrders:
    name = "summer_solar_feasible_bias"
    DEFAULTS = {"bias": False, "anomaly": False}

    def __init__(self, orders, combined=False):
        self.orders = orders
        if combined:
            self.name = f"{self.name}_anomaly"

    def fit_predict(self, split, params):
        frame = split.test_df
        base = frame[self.orders].to_numpy(dtype=float).reshape(len(frame), -1, 3)
        if not (params["bias"] or params["anomaly"]):
            return base
        # One extra storage slot is available for products whose original
        # orders leave exchange headroom on the chosen side.
        result = np.pad(base, ((0, 0), (0, 1), (0, 0)))
        history = pd.concat([split.train_df, frame])
        signal = volume_signal(history, params["bias"], params["anomaly"])[len(split.train_df):]
        limits = frame[["buy_cap", "sell_cap", "price_cap", "price_floor", _COUNT]].to_numpy(float)
        for i in np.flatnonzero(signal):
            buy_cap, sell_cap, ceiling, floor, count = limits[i]
            sign = 1 if signal[i] > 0 else -1
            cap = buy_cap if sign == 1 else sell_cap
            desired = abs(signal[i]) * cap / 180
            if cap > 0 and count > 0:
                _marketable(result[i], sign, desired, cap, ceiling if sign == 1 else floor, int(count))
        return result


def _marketable(book, sign, desired, capacity, price, count):
    active = np.flatnonzero((book[:, 0] == sign) & (book[:, 2] > 0))
    # Use integer exchange lots while resizing orders so summed MW remains
    # inside the permitted cap at the boundary.
    cap_lots = round(capacity * 1000)
    lots = np.rint(book[:, 2] * 1000).astype(int)
    at_limit = active[book[active, 1] == price]
    limit_lots = lots[at_limit].sum()
    added = min(round(desired * 1000), cap_lots - limit_lots)
    if added <= 0:
        return

    tail = active[book[active, 1] != price]
    tail = tail[np.argsort(sign * book[tail, 1], kind="stable")]
    excess = max(lots[active].sum() + added - cap_lots, 0)
    for i in tail:
        moved = min(lots[i], excess)
        lots[i] -= moved
        excess -= moved
        if not excess:
            break

    if len(at_limit):
        market_slot = at_limit[0]
    else:
        resting = tail[lots[tail] > 0]
        if len(resting) >= count:
            market_slot = resting[1] if len(resting) >= 2 else resting[0]
            if len(resting) >= 2:
                lots[resting[0]] += lots[market_slot]
            lots[market_slot] = 0
        else:
            market_slot = np.flatnonzero(lots == 0)[0]
        book[market_slot, :2] = sign, price

    lots[market_slot] += added
    book[:, 2] = lots / 1000
    book[lots == 0] = 0.0
