"""One signed, zero-daily-mean MW correction. No access to prices or order functions."""

import numpy as np
import pandas as pd


class Native:
    name = "native_wind_MW"
    DEFAULTS = {}

    def fit_predict(self, split, params):
        return split.test_df["native"].to_numpy(float).copy()


class RampTiming(Native):
    name = "native_wind_ramp_timing"
    DEFAULTS = {"wind_ramp_timing": False}

    def fit_predict(self, split, params):
        base = super().fit_predict(split, params)
        if not params["wind_ramp_timing"]:
            return base
        # Completed-day sufficient statistics, used only after both independent clocks allow them.
        history = []
        blocks = []
        for scored, frame in ((False, split.train_df), (True, split.test_df)):
            for _, day in frame.groupby(frame.delivery_utc.dt.normalize(), sort=True):
                slope = day.ramp.to_numpy(float)
                x = slope - slope.mean()
                if scored:
                    gate, captured = day.gate_time.iloc[0], day.capture.iloc[0]
                    past = [(xy, xx) for end, seen, xy, xx in history if end <= gate and seen <= captured][-30:]
                    tau = 0.
                    if len(past) == 30:
                        xy, xx = np.sum(past, axis=0)
                        if xx > 0:
                            tau = np.clip(xy / xx, -1., 1.)
                    blocks.append(day.native.to_numpy(float) + tau * x)
                residual = (day.actual - day.blend - day.native).to_numpy(float)
                end = day.delivery_utc.iloc[-1] + pd.Timedelta(hours=1)
                history.append((end, day.release_seen.iloc[0], x @ (residual - residual.mean()), x @ x))
        return np.concatenate(blocks)
