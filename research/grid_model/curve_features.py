"""Reprice mature public auctions for today's change in expected net electricity demand."""

import numpy as np

from bot.impact import clear


def attach_curve_forecasts(frame, curves):
    expected = {
        k: frame[[f"{k}_forecaster_{p}" for p in range(1, 5)]].mean(axis=1).to_numpy()
        for k in ("load", "solar", "wind")
    }
    net = expected["load"] - expected["solar"] - expected["wind"]
    # D-2 is the last fully released book, D-7 aligns the weekday and hour.
    for days in (2, 7):
        hours = 24 * days
        result = np.full(len(frame), np.nan)
        for i in range(hours, len(frame)):
            previous = i - hours
            price, sell, buy = curves[previous]
            delta = net[i] - net[previous]
            if np.isfinite(delta):
                # Shift both signs via the corresponding side to keep cumulative
                # quantities nonnegative. Fall back to the permitted price cap
                # if every observed supply step is exhausted.
                forecast, _ = clear(price, sell + max(-delta, 0), buy + max(delta, 0))
                result[i] = forecast if np.isfinite(forecast) else frame.price_cap.iat[i]
        frame[f"merit_shift_{days}d"] = result
    return frame
