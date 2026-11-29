"""Read-only check: do HB14, H13/WEAK_S, Saturday weak-buy and the v2rs aggressive OFF change the live book
once the unified R_hat MM reprices everything? Runs bot.strategy.decide on 2024 history days (briefs built from
the archive outlook), never as the live writer, so no runs/live file is read or written by the rhat/v2rd/v2rb
caches (their file paths resolve to None outside bot/run.py).

    .venv/bin/python -I research/model_review_opus_a/check_dead_flags.py
"""

from __future__ import annotations

import contextlib
import io
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from bot import _v1_core as v1  # noqa: E402
import bot.strategy as S  # noqa: E402

assert not S._live_writer
OUT = v1.history_outlook()
H = v1.load_history()
SP = pd.DataFrame({"delivery_utc": H["delivery_utc"], "spread": H["spread_eur_mwh"], "da": H["day_ahead_price_eur_mwh"]})
LIM = {"price_floor_eur_mwh": -500.0, "price_cap_eur_mwh": 4000.0, "max_orders_per_side_per_product": 10,
       "max_buy_mw_per_product": 180.0, "max_sell_mw_per_product": 180.0}


def brief(day: pd.Timestamp) -> dict:
    hours = pd.date_range(day, periods=24, freq="h", tz="UTC")
    rows = OUT.loc[hours].reset_index()
    rows["delivery_utc"] = rows["delivery_utc"].map(lambda t: t.isoformat())
    rows = rows.drop(columns=["delivery_day", "gate_utc"]).to_dict("records")
    return {"delivery_day": str(day.date()), "products": [h.isoformat() for h in hours],
            "order_constraints": dict(LIM), "outlook": rows}


def spreads_at(day: pd.Timestamp) -> pd.DataFrame:
    gate = day - pd.Timedelta(hours=12)
    return SP[SP["delivery_utc"] + pd.Timedelta(hours=1) <= gate].reset_index(drop=True)


def run(day, flags=None):
    flags = flags or {}
    saved = {}
    for (mod, name), val in flags.items():
        saved[(mod, name)] = getattr(mod, name)
        setattr(mod, name, val)
    try:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            orders = S.decide(brief(day), spreads_at(day))
        return orders, buf.getvalue()
    finally:
        for (mod, name), val in saved.items():
            setattr(mod, name, val)


def key(orders):
    return {(o["delivery_utc"], o["side"], i): (o["price_eur_mwh"], o["volume_mw"])
            for i, o in enumerate(sorted(orders, key=lambda o: (o["delivery_utc"], o["side"], o["price_eur_mwh"])))}


def diff(a, b):
    ka, kb = key(a), key(b)
    if ka.keys() != kb.keys():
        return f"different order sets ({len(a)} vs {len(b)})"
    dp = max(abs(ka[k][0] - kb[k][0]) for k in ka)
    dv = max(abs(ka[k][1] - kb[k][1]) for k in ka)
    return f"max|dprice| {dp:.3f} EUR, max|dvol| {dv:.3f} MW"


rs, rd = S.strategy_v2rs, S.strategy_v2rd
days = pd.date_range("2024-09-20", "2024-10-19", freq="D", tz="UTC")
for d in days[:-6]:  # warm the in-memory R_hat / D̂ / Ŝ caches
    run(d)
for d in days[-6:]:
    base, log = run(d)
    uni = "rhat-unified" in log
    print(f"{d.date()} dow={d.day_of_week} unified={uni} n={len(base)}")
    variants = {
        "HB14 off (HOUR_DAYS=0)": {(rd, "HOUR_DAYS"): 0},
        "H13 off (WEAK_S=0)": {(rs, "WEAK_S"): 0.0},
        "Saturday weak-buy flag off": {(S, "SATURDAY_WEAK_BUY_NO_EXTRA"): False},
        "aggressive OFF 20->5": {(rs, "OFF"): 5.0},
        "SIZE_BETA 0.025->0.05": {(S, "SIZE_BETA"): 0.05},
    }
    for name, fl in variants.items():
        o, _ = run(d, fl)
        print(f"   {name:28s} unified: {diff(base, o)}")
    # same toggles on the fallback book (unified off) to show they are live there
    fb, _ = run(d, {(S, "RHAT_UNIFIED_ALPHA"): 0.0})
    for name, fl in list(variants.items())[:4]:
        o, _ = run(d, {(S, "RHAT_UNIFIED_ALPHA"): 0.0, **fl})
        print(f"   {name:28s} fallback: {diff(fb, o)}")
