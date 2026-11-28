"""V2RS wind downside guard; no live integration or order submission."""

from __future__ import annotations

from contextlib import nullcontext
from functools import lru_cache
from unittest.mock import patch

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

from bot import fuel_live, strategy, strategy_v2, strategy_v2rb, strategy_v2rd
from bot.features import SPREAD_PER_MW
from sf_harness.problems.wind_tail_replay import LIMITS, TIME, WIND, WIND_INPUTS, archive_brief, archive_inputs, archive_quotes

SHORTFALL_MW = 1000.
NEIGHBORS = 200
HOUR = pd.Timedelta(hours=1)


def outlook_features(rows):
    """One delivery day at a time; neighbors never use hours outside its gate-known outlook."""
    wind = rows[WIND_INPUTS[:-1]].to_numpy(float)
    capacity = rows[WIND_INPUTS[-1]].to_numpy(float)
    capacity = np.where(capacity > 0, capacity, np.nan)
    levels = wind / capacity[:, None]
    center = levels.mean(axis=1)
    spread = np.ptp(levels, axis=1)
    prev, following = np.r_[center[0], center[:-1]], np.r_[center[1:], center[-1]]
    return np.column_stack((center, levels - center[:, None], spread, center - prev, following - center,
                            np.full(len(center), np.mean(center))))


def excess_shortfall(rows):
    return np.maximum(rows[WIND_INPUTS[:-1]].to_numpy(float).min(axis=1) - rows[WIND].to_numpy() - SHORTFALL_MW, 0.)


@lru_cache(maxsize=1)
def training_examples():
    rows = archive_inputs()
    panels = [day for _, day in rows.groupby(rows[TIME].dt.floor("D"), sort=True) if len(day) == 24]
    X = np.concatenate([outlook_features(day) for day in panels])
    complete = pd.concat(panels, ignore_index=True)
    y = excess_shortfall(complete)
    eligible = np.isfinite(X).all(axis=1) & np.isfinite(y)
    end = complete[TIME] + HOUR
    return X[eligible], y[eligible], end[eligible].astype("int64").to_numpy()


@lru_cache(maxsize=32)
def fitted(month_cutoff):
    X, y, ends = training_examples()
    eligible = ends <= month_cutoff.value
    X, y = X[eligible], y[eligible]
    if len(y) < NEIGHBORS:
        raise ValueError("Insufficient completed history to fit the wind tail")
    mean, scale = X.mean(axis=0), X.std(axis=0)
    scale[scale == 0] = 1.
    return cKDTree((X - mean) / scale), mean, scale, y, y.mean()


def tail_model(gate):
    # Freeze monthly as of gate month; live labels never enter the fit.
    return fitted(min(gate.normalize().replace(day=1), pd.Timestamp("2025-01-01", tz="UTC")))


def expected_excess(day, gate):
    tree, mean, scale, y, prior = tail_model(gate)
    X = outlook_features(day)
    ok = np.isfinite(X).all(axis=1)
    spread = np.zeros(len(day))
    if ok.any():
        _, index = tree.query((X[ok] - mean) / scale, k=NEIGHBORS)
        spread[ok] = np.maximum(y[index].mean(axis=1) - prior, 0.) * -SPREAD_PER_MW["wind"]
    return spread


@lru_cache(maxsize=1)
def archived_marks():
    return archive_inputs()[[TIME, "day_ahead_price_eur_mwh", "spread_eur_mwh"]].dropna().rename(
        columns={"day_ahead_price_eur_mwh": "da", "spread_eur_mwh": "spread"}
    )


def archive_context(day):
    brief = archive_brief(day)
    gate = strategy_v2._gate(brief)
    marks = archived_marks()
    spreads = marks.loc[marks[TIME] + HOUR <= gate]
    quotes = archive_quotes().get(str(brief["delivery_day"]), [])
    return dict(brief, _fuel_quotes=quotes), spreads


class _V2RSReplay:
    DEFAULTS = {}
    use_fuel = False
    use_solar = True  # historical V2RS policy
    use_deployed_selector = False
    ORACLE = False

    def fit_predict(self, split, params):
        from bot import _v2rb_core
        from bot.run import clip

        frame, warm = split.test_df, split.train_df
        live = "gate" in frame
        guard = self.ORACLE or params.get("wind_shortfall_veto", False)
        if self.use_deployed_selector and not getattr(strategy, "_wind_active", False):
            raise ValueError("Replay the deployed comparator from the wind-level strategy snapshot")
        n = max((g.brief["order_constraints"].get("max_orders_per_side_per_product") or 1
                 for g in frame["gate"].iloc[::24]), default=1) if live else LIMITS["order_count"]
        actions = np.zeros((len(frame), 2 * n, 3))
        shadow_state = {}
        native = None
        original_book = strategy_v2rd.book

        def capture(brief, pred, bias):
            nonlocal native
            if native is None:
                native = pred.set_index(TIME)["s_hat"]
            return original_book(brief, pred, bias)

        def write_shadow(game, days):
            shadow_state.clear()
            shadow_state.update(days)

        def book(brief, spreads, day=None):
            nonlocal native
            native = None
            if self.use_fuel:
                brief = dict(brief, _fuel_status={}, _fuel_game="wind-tail-offline")
            orders = strategy.decide(brief, spreads)
            if day is not None and guard and native is not None:
                edge = native.reindex(day[TIME]).to_numpy()
                gate = strategy_v2._gate(brief)
                if self.ORACLE:
                    prior = tail_model(gate)[-1]
                    spread_risk = np.maximum(excess_shortfall(day) - prior, 0.) * -SPREAD_PER_MW["wind"]
                else:
                    spread_risk = expected_excess(day[[*WIND_INPUTS]], gate)
                drop = set(day.loc[(edge < 0) & (spread_risk >= -edge), TIME])
                orders = [o for o in orders if o["side"] != "sell" or o["delivery_utc"] not in drop]
            caps = brief["order_constraints"]
            return clip(orders, caps, set(brief["products"]))

        strat_store = pd.Series(dtype=float, index=pd.DatetimeIndex([], tz="UTC"))
        strategy_v2rd._DHAT.clear()
        strategy_v2rd._loaded = False
        _v2rb_core._live.clear()
        with (
            patch.object(strategy_v2rb, "SOLAR", self.use_solar),
            patch.object(strategy, "_wind_active", False, create=True) if not self.use_deployed_selector else nullcontext(),
            patch.object(strategy_v2rd, "dhat_file", return_value=None),
            patch.object(_v2rb_core, "_seed", return_value=strat_store),
            patch.object(_v2rb_core, "live_file", return_value=None, create=True),
            patch.object(fuel_live, "read_state", side_effect=lambda game: shadow_state.copy()),
            patch.object(fuel_live, "write_state", side_effect=write_shadow),
            patch.object(strategy_v2rd, "book", side_effect=capture) if guard else nullcontext(),
        ):
            if live:
                for gate in warm["gate"]:
                    book(gate.brief, gate.spreads)
            else:
                # Prime both stateful policies identically with the month before the scored panel.
                warm = warm[warm[TIME].ge(frame[TIME].iloc[0] - pd.Timedelta(days=30))]
                for _, day in warm.groupby(warm[TIME].dt.floor("D"), sort=True):
                    if len(day) == 24:
                        book(*archive_context(day))
            for position in range(0, len(frame), 24):
                day = frame.iloc[position:position + 24]
                if live:
                    gate = day["gate"].iloc[0]
                    brief, spreads = gate.brief, gate.spreads
                else:
                    brief, spreads = archive_context(day)
                product_index = {t: position + h for h, t in enumerate(brief["products"])}
                used = {}
                for order in book(brief, spreads, day):
                    row = product_index[order.delivery_utc]
                    slot = used.get(row, 0)
                    actions[row, slot] = (1 if order.side == "buy" else -1, order.price_eur_mwh, order.volume_mw)
                    used[row] = slot + 1
        return actions


class V2RSControl(_V2RSReplay):
    name = "wind_tail_v2rs"


class FuelControl(_V2RSReplay):
    name = "wind_tail_fuel_nosolar"
    use_fuel = True
    use_solar = False  # frozen pre-wind-level parent for the veto experiment


class DeployedWindLevel(FuelControl):
    name = "wind_tail_deployed_wind_level"
    use_deployed_selector = True


class WindShortfallVeto(FuelControl):
    name = "wind_shortfall_veto"
    DEFAULTS = {"wind_shortfall_veto": False}


class PerfectWindShortfallVeto(WindShortfallVeto):
    name = "perfect_wind_shortfall_veto"
    ORACLE = True
