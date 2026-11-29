"""Stage 0 screen for a wind-overshoot BUY->SELL action. Trades exactly the live reference (orders unchanged).

Mirror of `wind_flip_screen`: a walk-forward logistic gives P(realised wind - DA-blend wind > +1000 MW) from the same
gate-known inputs; on hours where the reference net-BUYs it prints how flagged hours did (count, distinct days, mean
spread, share with spread < 0 = the buy loses, Wilson lower bound, AUC) as one `OVER_SCREEN {json}` stderr line per call.
Live hours have no wind actuals in the panel and are scored on the spread sign only.
"""

from __future__ import annotations

import json
import sys
from copy import deepcopy
from functools import lru_cache

import numpy as np
import pandas as pd

from bot import _v2_core as v2, strategy_v2
from bot.features import PROVIDERS, da_blend
from sf_harness.problems.live_market import PRICE, SETTLEMENT
from sf_harness.strategies.live_bots import BotOrders
from sf_harness.strategies.wind_flip_screen import (
    ARCHIVE_END, PRIMARY, THRESHOLDS, auc, features, fit_logistic, predict_logistic, wilson_lower,
)

OVERSHOOT_MW = 1000.0


@lru_cache(maxsize=1)
def _history():
    h = v2.history_frame().reset_index()
    h = h.dropna(subset=["wind_mw"] + [f"wind_{p}" for p in PROVIDERS] + ["wind_installed_mw"]).reset_index(drop=True)
    h["delivery_utc"] = pd.to_datetime(h["delivery_utc"], utc=True)
    h["event"] = (h["wind_mw"] - da_blend(h)["wind_da"] > OVERSHOOT_MW).astype(float)
    return h


@lru_cache(maxsize=64)
def _model(cutoff_ns: int, use_rev: bool):
    h = _history()
    tr = h[h["delivery_utc"] < pd.Timestamp(cutoff_ns, tz="UTC")]
    if use_rev:
        tr = tr[tr["wind_rev"].notna()]
    if len(tr) < 2000 or tr["event"].nunique() < 2:
        return None
    return fit_logistic(features(tr, use_rev), tr["event"].to_numpy())


def _screen(frame: pd.DataFrame, actions: np.ndarray) -> dict:
    hist = _history().set_index("delivery_utc")
    rows = []
    for position in range(0, len(frame), 24):
        day = frame.iloc[position:position + 24]
        gate = day["gate"].iloc[0]
        dframe = strategy_v2.day_frame(deepcopy(gate.brief), gate.spreads.copy())
        if dframe is None or len(dframe) != 24:
            continue
        use_rev = bool(dframe["wind_rev"].notna().all()) if "wind_rev" in dframe else False
        t0 = pd.Timestamp(day["delivery_utc"].iloc[0])
        cutoff = (t0.normalize().replace(day=1) if t0 < ARCHIVE_END else ARCHIVE_END) - pd.Timedelta(days=1)
        model = _model(cutoff.value, use_rev)
        if model is None:
            continue
        p = predict_logistic(model, features(dframe.reset_index(drop=True), use_rev))
        net = (actions[position:position + 24, :, 0] * actions[position:position + 24, :, 2]).sum(1)
        spread = day[SETTLEMENT].to_numpy(float) - day[PRICE].to_numpy(float)
        for i in range(24):
            ts = pd.Timestamp(day["delivery_utc"].iloc[i])
            event = float(hist["event"].get(ts, np.nan)) if t0 < ARCHIVE_END else np.nan
            rows.append((ts, p[i], net[i], spread[i], event, use_rev))
    d = pd.DataFrame(rows, columns=["t", "p", "net", "spread", "event", "rev"])
    out = {"hours_scored": len(d), "rev_share": float(d["rev"].mean()) if len(d) else None}
    for panel, sel in (("archive", d["t"] < ARCHIVE_END), ("live", d["t"] >= ARCHIVE_END)):
        e = d[sel & (d["net"] > 0)]  # reference net-buys
        loses = (e["spread"] < 0).astype(float)
        res = {"eligible_buy_hours": len(e), "base_rate_spread_neg": float(loses.mean()) if len(e) else None,
               "auc_spread_neg": auc(e["p"].to_numpy(), loses.to_numpy()) if len(e) else None}
        if panel == "archive":
            res["auc_event"] = auc(e["p"].to_numpy(), e["event"].fillna(0).to_numpy())
            res["base_rate_event"] = float(e["event"].mean()) if len(e) else None
        for th in THRESHOLDS:
            f = e[e["p"] >= th]
            k = int((f["spread"] < 0).sum())
            r = {"n": len(f), "days": int(f["t"].dt.floor("D").nunique()),
                 "mean_spread": float(f["spread"].mean()) if len(f) else None,
                 "neg_share": k / len(f) if len(f) else None, "neg_wilson_lo": wilson_lower(k, len(f))}
            if panel == "archive":
                ke = int(f["event"].sum())
                r["event_share"] = ke / len(f) if len(f) else None
                r["event_wilson_lo"] = wilson_lower(ke, len(f))
            if th == PRIMARY:
                r["by_month_n"] = {str(m): int(c) for m, c in f.groupby(f["t"].dt.strftime("%Y-%m")).size().items()}
            res[f"p>={th}"] = r
        out[panel] = res
    return out


class WindOverScreen(BotOrders):
    DEFAULTS = {}

    def __init__(self):
        super().__init__("active")
        self.name = "wind_over_screen"

    def fit_predict(self, split, params):
        actions = super().fit_predict(split, params)
        try:
            print("OVER_SCREEN " + json.dumps(_screen(split.test_df, actions), default=str), file=sys.stderr, flush=True)
        except Exception as error:  # diagnostic only: never fail the run
            print(f"OVER_SCREEN_ERROR {type(error).__name__}: {error}", file=sys.stderr, flush=True)
        return actions


STRATEGY = WindOverScreen()
