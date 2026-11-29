"""Independent Nova v3 overlays on the active bot's final order ladder."""

from __future__ import annotations

from unittest.mock import patch

import numpy as np
import pandas as pd

from bot import _v1_core, _v2_core, strategy as live, strategy_v2 as v2, strategy_v2rs as v2rs
from bot.features import DA_WEIGHTS, PROVIDERS
from sf_harness.strategies.live_bots import BotOrders

LOAD_COLUMNS = [f"load_{provider}" for provider in PROVIDERS]
LOAD_WINDOW = pd.Timedelta(days=45)
HOUR = pd.Timedelta(hours=1)


def load_disagreement(brief):
    outlook = _v1_core.outlook_from_brief(brief)
    if outlook is None and not brief.get("outlook"):
        outlook = _v2_core.history_frame().reindex(brief["products"])
    if outlook is None or not set(LOAD_COLUMNS).issubset(outlook.columns):
        return pd.Series(dtype=float)
    load = outlook[LOAD_COLUMNS].reindex(brief["products"]).astype(float)
    return (load["load_forecaster_3"] - load @ DA_WEIGHTS["load"]) / 1000.0


class LoadCalibration:
    def __init__(self):
        self.observations = {}

    def fit(self, gate, spreads):
        start = gate - LOAD_WINDOW
        self.observations = {t: values for t, values in self.observations.items() if t >= start}
        if not self.observations or spreads.empty:
            return 0.0, {}
        known = spreads[["delivery_utc", "spread"]].copy()
        known["delivery_utc"] = pd.to_datetime(known["delivery_utc"], utc=True)
        known = known.loc[known["delivery_utc"] + HOUR <= gate].drop_duplicates("delivery_utc", keep="last")
        observed = pd.DataFrame.from_dict(self.observations, orient="index", columns=["signal", "load"])
        sample = observed.join(known.set_index("delivery_utc"), how="inner").dropna()
        hours_per_day = sample.groupby(sample.index.normalize())["signal"].transform("size")
        sample = sample.loc[hours_per_day.eq(24)]
        if len(sample) < 14 * 24:
            return 0.0, {}
        sample["residual"] = sample["spread"] - sample["signal"]
        hourly = sample.groupby(sample.index.hour)
        centered = sample - hourly.transform("mean")
        design = centered[["signal", "load"]].to_numpy()
        if np.linalg.matrix_rank(design) < 2:
            return 0.0, {}
        slope = np.linalg.lstsq(design, centered["residual"], rcond=None)[0][1]
        return 0.5 * slope, hourly["load"].mean().to_dict()


class NovaV3(BotOrders):
    DEFAULTS = {
        "cut_weak": False,
        "weak_cutoff": 25.0,
        "flip_weak": False,
        "attenuate_midday_buy": False,
        "f3_load": False,
        "restore_strong_sizing": False,
    }

    def __init__(self):
        super().__init__("active")
        self.name = "nova_v3"

    def fit_predict(self, split, params):
        flags = {**self.DEFAULTS, **params}
        weak_cutoff = float(flags["weak_cutoff"])
        if flags["cut_weak"] and (not np.isfinite(weak_cutoff) or weak_cutoff < 0):
            raise ValueError("weak_cutoff must be a finite nonnegative spread magnitude")
        if not any(flags[key] for key, default in self.DEFAULTS.items() if isinstance(default, bool)):
            return super().fit_predict(split, params)
        calibration = LoadCalibration()
        native_decide, native_ladder = live.decide, v2rs.ladder
        native_beta_ladder = getattr(live, "beta_ladder", None)
        if flags["restore_strong_sizing"] and getattr(live, "SIZE_BETA", None) != 0.05:
            raise ValueError("The sizing comparison requires the active beta=0.05 policy")

        def decide(brief, spreads):
            limits = brief["order_constraints"]
            quantity_cap = getattr(live, "QMAX_MW", None)
            slope, load_by_hour = 0.0, {}
            load = pd.Series(dtype=float)
            if flags["f3_load"]:
                load = load_disagreement(brief)
                slope, load_by_hour = calibration.fit(v2._gate(brief), spreads)

            def side_cap(signal):
                side = "buy" if signal > 0 else "sell"
                cap = float(limits.get(f"max_{side}_mw_per_product") or 0.0)
                return cap if quantity_cap is None else min(cap, quantity_cap)

            def apply(native, s_hat, d_hat, cap_mw, n, lo, hi):
                delivery = pd.to_datetime(v2.ladder_delivery.get(), utc=True)
                deviation = load.get(delivery, np.nan)
                if np.isfinite(deviation) and np.isfinite(s_hat):
                    calibration.observations[delivery] = (s_hat, deviation)
                    center = load_by_hour.get(delivery.hour, deviation)
                    s_hat += float(np.clip(slope * (deviation - center), -10.0, 10.0))
                    cap_mw = side_cap(s_hat)
                if flags["cut_weak"] and abs(s_hat) < weak_cutoff:
                    return []
                if flags["flip_weak"] and 0 < abs(s_hat) < 25:
                    s_hat = -s_hat
                    cap_mw = side_cap(s_hat)
                orders = native(s_hat, d_hat, cap_mw, n, lo, hi)
                if flags["attenuate_midday_buy"] and s_hat > 0 and delivery is not None and 9 <= delivery.hour <= 14:
                    return [(side, price, (round(volume * 1000) // 2) / 1000)
                            for side, price, volume in orders if round(volume * 1000) >= 2]
                return orders

            def ladder(s_hat, d_hat, cap_mw, n, lo, hi):
                return apply(native_ladder, s_hat, d_hat, cap_mw, n, lo, hi)

            def sized_ladder(s_hat, d_hat, cap_mw, n, lo, hi, _fallback):
                def native(s_hat, d_hat, cap_mw, n, lo, hi):
                    beta = 0.10 if flags["restore_strong_sizing"] and abs(s_hat) >= 25 else live.SIZE_BETA
                    with patch.object(live, "SIZE_BETA", beta):
                        return native_beta_ladder(s_hat, d_hat, cap_mw, n, lo, hi, native_ladder)

                return apply(native, s_hat, d_hat, cap_mw, n, lo, hi)

            with patch.object(v2rs, "ladder", ladder), patch.object(live, "beta_ladder", sized_ladder, create=True):
                return native_decide(brief, spreads)

        with patch.object(live, "decide", decide):
            return super().fit_predict(split, params)


strategy = NovaV3()
