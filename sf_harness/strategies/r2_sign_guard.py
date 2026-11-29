"""Round-2 conservative structural-disagreement guards (FINDINGS ``r2-sign-guard-k1``).

The guard acts only when two independently motivated conditions hold:

* the structural imbalance contribution inside v2 opposes the final book's Ŝ;
* the settled edge of those disagreeing hours over complete days D-2..D-29 is below
  1.8 EUR/MWh, the fixed 60 MW half-size break-even from research/sf_conf_size.

k1.1/k1.2/k1.3 retain the original orders and scale their volumes to 50/0/75 percent.
k1.4 replaces them with opposite-side orders at 25 percent volume and prices mirrored
around the actual D̂-plus-bias ladder anchor. No arm increases gross volume. The all-off
path delegates directly to live_bots:active; bot/strategy.py is not modified.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import patch

import numpy as np
import pandas as pd

from bot import _v1_core as v1
from sf_harness.strategies.live_bots import BotOrders

TRAILING_DAYS = 28
BREAK_EVEN_EUR_MWH = 1.8
MIN_TRAILING_OBS = 30
MIN_SETTLED_HOURS_PER_DAY = 20
ARMS = {"k1_1": (0.50, False), "k1_2": (0.0, False), "k1_3": (0.75, False), "k1_4": (0.25, True)}


def _disagreement(frame: pd.DataFrame) -> np.ndarray:
    s = frame["s_hat"].to_numpy(float)
    structural = frame["s_struct"].to_numpy(float)
    return np.isfinite(s) & np.isfinite(structural) & (np.sign(s) != np.sign(structural))


def trailing_disagreement_edge(
    spreads: pd.DataFrame,
    day: pd.Timestamp,
    predictions: dict[pd.Timestamp, pd.DataFrame],
    excluded_hours: frozenset[int] = frozenset(),
) -> tuple[float | None, int]:
    """Pooled settled sign-aligned edge on prior structural-disagreement hours.

    Only complete days strictly before D-1 are eligible. This excludes the partial D-1
    morning even though it is visible at the gate. Predictions were recorded at their
    own gates, before their outcomes were available.
    """
    if spreads is None or spreads.empty or "spread" not in spreads:
        return None, 0
    rows = spreads[["delivery_utc", "spread"]].dropna().copy()
    if rows.empty:
        return None, 0
    rows["t"] = pd.to_datetime(rows["delivery_utc"], utc=True)
    rows["day"] = rows["t"].dt.floor("D")
    complete = rows.groupby("day")["spread"].size()
    rows = rows.loc[~rows["t"].dt.hour.isin(excluded_hours)]
    latest = day - pd.Timedelta(days=1)
    earliest = day - pd.Timedelta(days=TRAILING_DAYS + 1)
    rows = rows.loc[(rows["day"] < latest) & (rows["day"] >= earliest)]
    rows = rows.drop_duplicates("t", keep="last")
    rows = rows.loc[rows["day"].isin(complete[complete >= MIN_SETTLED_HOURS_PER_DAY].index)]
    edges: list[np.ndarray] = []
    for past_day, group in rows.groupby("day"):
        pred = predictions.get(past_day)
        if pred is None:
            continue
        joined = group.merge(pred, left_on="t", right_index=True, how="inner")
        if joined.empty:
            continue
        dis = _disagreement(joined)
        if dis.any():
            edges.append(np.sign(joined.loc[dis, "s_hat"].to_numpy(float)) * joined.loc[dis, "spread"].to_numpy(float))
    if not edges:
        return None, 0
    edge = np.concatenate(edges)
    edge = edge[np.isfinite(edge)]
    if len(edge) < MIN_TRAILING_OBS:
        return None, int(len(edge))
    return float(edge.mean()), int(len(edge))


def apply_volume_guard(
    orders: list[dict[str, Any]],
    prediction: pd.DataFrame,
    limits: dict[str, Any],
    factor: float,
    flip: bool,
) -> tuple[list[dict[str, Any]], int]:
    """Bound each exposed hour's gross volume by factor times its original volume."""
    disagree = pd.Series(_disagreement(prediction), index=prediction.index)
    lo = float(limits["price_floor_eur_mwh"])
    hi = float(limits["price_cap_eur_mwh"])
    out: list[dict[str, Any]] = []
    changed: set[pd.Timestamp] = set()
    for order in orders:
        product = pd.Timestamp(order["delivery_utc"]).tz_convert("UTC")
        if product not in disagree.index or not bool(disagree.loc[product]):
            out.append(order)
            continue
        volume = np.floor(float(order["volume_mw"]) * factor * 1000.0) / 1000.0
        if volume <= 0:
            changed.add(product)
            continue
        new = dict(order)
        new["volume_mw"] = float(volume)
        if flip:
            anchor = float(prediction.at[product, "d_anchor"])
            if not np.isfinite(anchor):
                out.append(order)
                continue
            new["side"] = "sell" if order["side"] == "buy" else "buy"
            new["price_eur_mwh"] = round(float(min(hi, max(lo, 2.0 * anchor - float(order["price_eur_mwh"])))), 2)
        out.append(new)
        changed.add(product)
    return out, len(changed)


class R2SignGuard(BotOrders):
    DEFAULTS = {name: False for name in ARMS}
    name = "r2_sign_guard"

    def __init__(self) -> None:
        super().__init__("active")
        self.name = type(self).name

    def fit_predict(self, split, params):
        cfg = {**self.DEFAULTS, **(params or {})}
        enabled = [name for name in ARMS if cfg[name]]
        if not enabled:
            return super().fit_predict(split, {})
        if len(enabled) != 1:
            raise ValueError("Enable exactly one k1 arm")
        arm = enabled[0]
        factor, flip = ARMS[arm]

        import bot.strategy as active
        from bot import _v2_core as core, _v2r_core as core_r
        from bot import strategy_v2 as v2, strategy_v2r as v2r, strategy_v2rd as v2rd

        live_decide = active.decide
        base_predict_r = v2r.predict
        base_predict = v2.predict
        base_book = v2rd.book
        history: dict[pd.Timestamp, pd.DataFrame] = {}
        state: dict[str, Any] = {"inside": False, "current": None}
        stats = {"eligible_days": 0, "triggered_days": 0, "guarded_hours": 0, "trailing_obs": 0}

        def structural(brief, spreads) -> pd.Series | None:
            """Exact s_struct coefficient contribution used inside v2's final ridge."""
            try:
                day = v2.day_frame(brief, spreads)
                if day is None:
                    return None
                t_end = int(core.training_arrays()["t"].max()) + 1
                cutoff = min(int(v2._gate(brief).value), t_end)
                extras = all(c in day.columns and day[c].notna().all() for c in core.EXTRA_COLS)
                model = core_r.fitted(cutoff, extras, v2.LAM)["base"]
                names = [c for c in core.EXTRA_COLS if c in model["I_names"]]
                I = core.imbalance_features(core.with_da_view(day), names).reindex(columns=model["I_names"]).to_numpy()
                raw = model["c"][0] + sum(
                    model["c"][k + 1] * v1.ridge_predict(m, I)
                    for k, m in enumerate(model["imb"])
                )
                beta, mu, sd = model["final"]
                values = beta[-1] * (raw - mu[-1]) / sd[-1]
                return pd.Series(values, index=pd.DatetimeIndex(pd.to_datetime(day["delivery_utc"], utc=True)))
            except (KeyError, TypeError, ValueError, IndexError, FloatingPointError):
                return None

        def remember(pred: pd.DataFrame, anchors: np.ndarray | None = None) -> None:
            if pred is None or pred.empty or "s_struct" not in pred:
                return
            times = pd.DatetimeIndex(pd.to_datetime(pred["delivery_utc"], utc=True))
            frame = pd.DataFrame({
                "s_hat": pred["s_hat"].to_numpy(float),
                "s_struct": pred["s_struct"].to_numpy(float),
                "d_anchor": (pred["d_hat"].to_numpy(float) if anchors is None else np.asarray(anchors, float)),
            }, index=times)
            state["current"] = frame[~frame.index.duplicated(keep="last")]

        def predict_with_structure(original):
            def wrapped(brief, spreads, *args, **kwargs):
                pred = original(brief, spreads, *args, **kwargs)
                if pred is None or pred.empty:
                    return pred
                s_struct = structural(brief, spreads)
                if s_struct is None:
                    return pred
                out = pred.copy()
                out["s_struct"] = s_struct.reindex(pd.DatetimeIndex(pd.to_datetime(out["delivery_utc"], utc=True))).to_numpy()
                remember(out)
                return out
            return wrapped

        wrapped_predict_r = predict_with_structure(base_predict_r)
        wrapped_predict = predict_with_structure(base_predict)

        def recording_book(brief, pred, shift):
            hourly = v2rd.HOUR_DAYS > 0 and shift != 0.0
            anchors = []
            for product, row in zip(brief["products"], pred.itertuples(index=False)):
                hour_shift = v2rd._HOUR_SHIFT.get(pd.to_datetime(product, utc=True).hour, shift) if hourly else shift
                anchors.append(float(row.d_hat) + float(hour_shift))
            remember(pred, np.asarray(anchors))
            return base_book(brief, pred, shift)

        def guarded_decide(brief, spreads):
            if state["inside"]:
                return live_decide(brief, spreads)
            state["inside"] = True
            state["current"] = None
            day = pd.Timestamp(min(brief["products"])).tz_convert("UTC").floor("D")
            try:
                orders = live_decide(brief, spreads)
                pred = state["current"]
                if pred is None:
                    return orders
                edge, n = trailing_disagreement_edge(spreads, day, history, active.NIGHT_OFF_UTC)
                stats["trailing_obs"] += n
                if edge is not None:
                    stats["eligible_days"] += 1
                if edge is not None and edge < BREAK_EVEN_EUR_MWH:
                    stats["triggered_days"] += 1
                    orders, changed = apply_volume_guard(
                        orders, pred, brief["order_constraints"], factor, flip
                    )
                    stats["guarded_hours"] += changed
                history[day] = pred
                return orders
            finally:
                state["inside"] = False
                state["current"] = None

        with (
            patch.object(active, "decide", guarded_decide),
            patch.object(v2r, "predict", wrapped_predict_r),
            patch.object(v2, "predict", wrapped_predict),
            patch.object(v2rd, "book", recording_book),
        ):
            actions = super().fit_predict(split, {})
        print(f"K1_DIAGNOSTICS arm={arm} " + " ".join(f"{k}={v}" for k, v in stats.items()), flush=True)
        return actions


strategy = R2SignGuard()
