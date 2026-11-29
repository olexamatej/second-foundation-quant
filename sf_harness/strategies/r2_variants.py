"""Independent ex-ante R2 variants over the exact current live bot.

All defaults delegate directly to ``live_bots:active``.  Each enabled parameter is one
pre-registered mechanic; none uses the realised spread/regime of the scored day, public
rival PnL, or data released after the gate.  The patch is around v2rd.book, after v2rb's
normal state updates and before bot.strategy's normal hour/cap filters.
"""
from __future__ import annotations

from unittest.mock import patch

import numpy as np
import pandas as pd

from sf_harness.strategies.live_bots import BotOrders
from sf_harness.strategies.load_solar_anom import _levels


def _hourly_da_map(spreads: pd.DataFrame, gate: pd.Timestamp, dhat: dict, days: int) -> dict[int, float]:
    if not len(spreads) or "da" not in spreads or not dhat:
        return {}
    rows = spreads[["delivery_utc", "da"]].dropna().copy()
    t = pd.DatetimeIndex(pd.to_datetime(rows["delivery_utc"], utc=True))
    keep = (t >= gate - pd.Timedelta(days=days)) & (t + pd.Timedelta(hours=1) <= gate)
    rows = rows.loc[keep].assign(t=t[keep]).drop_duplicates("t", keep="last")
    rows["pred"] = rows["t"].map(dhat)
    rows = rows.dropna(subset=["pred"])
    if rows.empty:
        return {}
    err = rows["da"].astype(float) - rows["pred"].astype(float)
    by_day_hour = err.groupby([rows["t"].dt.floor("D"), rows["t"].dt.hour]).agg(["mean", "size"])
    by_hour = by_day_hour["mean"].groupby(level=1).agg(["mean", "size"])
    by_hour = by_hour.loc[by_hour["size"] >= 7]
    return {int(h): float(v) for h, v in by_hour["mean"].items()}


def _recent_risk(spreads: pd.DataFrame, gate: pd.Timestamp, shat: pd.Series, days: int = 14) -> tuple[float, float] | None:
    """Return recent residual MAE and signed mean from complete D-2..D-15 days."""
    if not len(spreads) or "spread" not in spreads or shat.empty:
        return None
    rows = spreads[["delivery_utc", "spread"]].dropna().copy()
    t = pd.DatetimeIndex(pd.to_datetime(rows["delivery_utc"], utc=True))
    rows = rows.assign(t=t).drop_duplicates("t", keep="last")
    rows["pred"] = rows["t"].map(shat)
    rows = rows.dropna(subset=["pred"])
    if rows.empty:
        return None
    residual = rows["spread"].astype(float) - rows["pred"].astype(float)
    by_day = residual.groupby(rows["t"].dt.floor("D")).agg(["mean", "size"])
    by_day["mae"] = residual.abs().groupby(rows["t"].dt.floor("D")).mean()
    by_day = by_day.loc[by_day["size"] >= 20]
    end = gate.normalize()  # D-1 midnight: complete days through D-2 only
    by_day = by_day.loc[(by_day.index < end) & (by_day.index >= end - pd.Timedelta(days=days))]
    if len(by_day) < 5:
        return None
    ages = (end - by_day.index) / pd.Timedelta(days=1)
    w = np.exp(-np.asarray(ages, float) / max(days / 2, 1.0))
    mae = float(np.sum(w * by_day["mae"].to_numpy(float)) / np.sum(w))
    mean = float(np.sum(w * by_day["mean"].to_numpy(float)) / np.sum(w))
    return mae, mean


def _day_conflict(spreads: pd.DataFrame, gate: pd.Timestamp) -> float | None:
    """Mean settled spread over complete D-2..D-4, never partial D-1."""
    if not len(spreads) or "spread" not in spreads:
        return None
    t = pd.DatetimeIndex(pd.to_datetime(spreads["delivery_utc"], utc=True))
    rows = spreads[["spread"]].copy()
    rows["t"] = t
    rows = rows.dropna(subset=["spread"]).drop_duplicates("t", keep="last")
    by_day = rows.groupby(rows["t"].dt.floor("D"))["spread"].agg(["mean", "size"])
    end = gate.normalize()  # D-1 midnight: complete D-2..D-4, never partial D-1
    by_day = by_day.loc[(by_day.index < end) & (by_day.index >= end - pd.Timedelta(days=4))]
    by_day = by_day.loc[by_day["size"] >= 20]
    if len(by_day) < 3:
        return None
    return float(by_day["mean"].mean())


class R2Variants(BotOrders):
    DEFAULTS = {
        "buy_shrink": 0.0,       # shrink positive s_hat by this fraction
        "conflict_cap": 0.0,     # MW cap when today's sign opposes trailing settled day
        "risk_shrink": 0.0,     # shrink by trailing OOS residual MAE
        "hourly_da": 0.0,        # blend trailing per-hour DA-Dhat bias into limits
        "anom_c": 0.0,           # gate-known load/solar same-weekday anomaly shift
        "size_k": 0.0195,        # sizing-only slope; 0.0195 is incumbent
    }

    def __init__(self):
        super().__init__("active")
        self.name = "r2_variants"

    def fit_predict(self, split, params):
        p = {key: float(params.get(key, default)) for key, default in self.DEFAULTS.items()}
        active_keys = [k for k in self.DEFAULTS if p[k] != self.DEFAULTS[k]]
        if not active_keys:
            return super().fit_predict(split, {})

        import bot.strategy as active
        from bot import _v2rb_core as core_b, strategy_v2 as v2, strategy_v2r as v2r, strategy_v2rd as v2rd
        from bot import strategy_v2rs as rs
        from bot import _v1_core as v1

        try:
            archive = v1.history_outlook()
        except (ValueError, OSError):
            archive = None
        seen: dict[pd.Timestamp, tuple[float, float]] = {}
        base_decide, base_book = active.decide, v2rd.book
        base_ladder = rs.ladder
        risk_days = 0

        def decide(brief, spreads):
            nonlocal risk_days
            gate = pd.Timestamp(brief.get("simulated_gate_at") or v2._gate(brief)).tz_convert("UTC")
            day = pd.Timestamp(brief.get("delivery_day") or min(brief["products"])).normalize()
            levels = _levels(brief, archive)
            if levels is not None:
                seen[day] = levels
            anomaly = 0.0
            if p["anom_c"]:
                refs = [seen.get(day - pd.Timedelta(days=k)) for k in (7, 14)]
                if levels is not None and all(ref is not None for ref in refs):
                    z = ((levels[0] - (refs[0][0] + refs[1][0]) / 2) / 1500.0
                         - (levels[1] - (refs[0][1] + refs[1][1]) / 2) / 500.0)
                    anomaly = p["anom_c"] * float(np.clip(z, -2.0, 2.0))

            trailing = _day_conflict(spreads, gate) if p["conflict_cap"] else None
            risk = _recent_risk(spreads, gate, core_b.store()) if p["risk_shrink"] else None

            risk: tuple[float, float] | None = None

            def book(context, prediction, bias):
                nonlocal risk
                if p["risk_shrink"]:
                    # Record the raw v2r forecast at its own gate before consulting residuals.
                    raw = v2r.predict(context, spreads)
                    if raw is not None:
                        core_b.record(raw["delivery_utc"], raw["s_hat"])
                    risk = _recent_risk(spreads, gate, core_b.store())
                s = prediction["s_hat"].astype(float).to_numpy() + anomaly
                if p["buy_shrink"]:
                    s = np.where(s > 0, s * (1.0 - np.clip(p["buy_shrink"], 0.0, 1.0)), s)
                if p["conflict_cap"] and trailing is not None:
                    mean = float(np.nanmean(s))
                    if np.isfinite(mean) and mean * trailing < 0:
                        limit = 2.0 * v2.K_REAL * p["conflict_cap"]
                        s = np.clip(s, -limit, limit)
                if p["risk_shrink"] and risk is not None:
                    # MAE 20 EUR/MWh is the neutral scale; larger historical error shrinks the book.
                    factor = 1.0 / (1.0 + p["risk_shrink"] * max(risk[0], 0.0) / 20.0)
                    s = s * np.clip(factor, 0.0, 1.0)
                if p["size_k"] != v2.K_REAL:
                    def sized_ladder(sh, dh, cap, n, lo, hi):
                        cap2 = min(cap, abs(sh) / (2.0 * p["size_k"])) if np.isfinite(sh) and sh != 0 else cap
                        return base_ladder(sh, dh, cap2, n, lo, hi)
                    ladder = sized_ladder
                else:
                    ladder = base_ladder
                # Patch v2.ladder, which v2rd.book uses, while retaining active's recording/filtering.
                old_v2_ladder = v2.ladder
                v2.ladder = ladder
                try:
                    if p["hourly_da"] and da_map:
                        # Existing scalar bias remains the fallback for hours without enough history.
                        d_adjust = np.array([da_map.get(int(t.hour), bias) for t in pd.to_datetime(prediction["delivery_utc"], utc=True)])
                        pred2 = prediction.assign(s_hat=s, d_hat=prediction["d_hat"].to_numpy(float) + p["hourly_da"] * (d_adjust - bias))
                    else:
                        pred2 = prediction.assign(s_hat=s)
                    return base_book(context, pred2, bias)
                finally:
                    v2.ladder = old_v2_ladder

            with patch.object(v2rd, "book", book):
                result = base_decide(brief, spreads)
            if p["risk_shrink"] and risk is not None:
                risk_days += 1
            return result

        with patch.object(active, "decide", decide):
            result = super().fit_predict(split, {})
        if not any(p[k] != self.DEFAULTS[k] for k in self.DEFAULTS):
            return result
        if p["risk_shrink"]:
            print(f"r2_variants risk_shrink: active on {risk_days} days; trailing store has {len(core_b.store())} hours")
        return result


strategy = R2Variants()
