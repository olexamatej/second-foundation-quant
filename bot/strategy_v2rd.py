"""Strategy v2rd: v2r (bot/strategy_v2r.py) with the D̂ bias removed from the limit prices.

Live, v2's DA ridge (D̂) runs ~+25 EUR/MWh high, so sell limits sit above DA and most sells do not fill. v2rd
prices v2r's ladder off D̂ + bias, bias = mean(DA − D̂) over hours t with gate − 7 d ≤ t and t + 1 h ≤ gate
(the products ended by the gate: those are the only hours whose DA is in `spreads`, so nothing after the gate
is read even if the caller passes more). Ŝ, side and size are v2r's, unchanged.

D̂ of a past hour is the value this module computed when it decided that hour's day (same model, same cutoff,
same inputs as the live book), kept in `_DHAT` and appended to dhat_file() (one row per product: delivery_utc,
d_hat, gate, written_utc). warm() / the first decide load it (last row per delivery_utc wins, corrupt rows
skipped), so a restart keeps the bias. A failed write never affects the book. The file is env SF_V2RD_DHAT, else
runs/live/v2rd_dhat.jsonl only inside the live bot (main script bot/run.py); backtests and other importers get no
file, so they neither read nor pollute the live cache.

Requires a `da` column in `spreads` (runs/rehearsal/fix_da_run.diff). Fallbacks:
  * no `da` column, or fewer than MIN_HOURS cached hours with DA → exactly strategy_v2r.decide;
  * any exception → strategy_v2.decide.
Research: research/lag1 (variant v2r_dadj); verification: research/lag1/bt_v2rd.py, live_replay_v2rd.py.
"""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from bot import strategy_v2 as v2
from bot import strategy_v2r as v2r

WINDOW = pd.Timedelta(days=7)
MIN_HOURS = 12
MAX_ABS_BIAS = 100.0  # EUR/MWh; a larger estimate means bad inputs, so trade v2r instead
# HB (research/sf_r8_hf): when HOUR_DAYS > 0, each product's limits use the mean DA − D̂ of its own UTC hour over
# the last HOUR_DAYS days (same causality as bias()); an hour with < HOUR_MIN points keeps the global bias.
# 0 = off (exactly the global bias). The live selector bot/strategy.py sets it.
HOUR_DAYS = 0
HOUR_MIN = 3
_HOUR_SHIFT: dict[int, float] = {}  # UTC hour -> bias, refreshed by every bias() call
_DHAT: dict[pd.Timestamp, float] = {}  # delivery_utc -> D̂ used for that hour's book
_loaded = False


def dhat_file() -> Path | None:
    if os.environ.get("SF_V2RD_DHAT"):
        return Path(os.environ["SF_V2RD_DHAT"])
    main = Path(getattr(sys.modules.get("__main__"), "__file__", "") or "x").resolve()
    root = Path(__file__).resolve().parents[1]
    return root / "runs/live/v2rd_dhat.jsonl" if main == root / "bot" / "run.py" else None


def load(path: Path | None = None) -> int:
    """Merge the persisted D̂ rows into _DHAT (file order: the last row per delivery_utc wins). Returns rows used."""
    global _loaded
    _loaded = True
    n = 0
    path = path or dhat_file()
    if path is None:
        return 0
    try:
        lines = path.read_text().splitlines()
    except OSError:
        return 0
    for line in lines:
        try:
            r = json.loads(line)
            t, v = pd.Timestamp(r["delivery_utc"]).tz_convert("UTC"), float(r["d_hat"])
            if np.isfinite(v):
                _DHAT[t] = v
                n += 1
        except Exception:  # corrupt / partial row
            continue
    return n


def warm() -> None:
    v2r.warm()
    if not _loaded:
        load()


def persist(t: pd.Series, d: np.ndarray, gate: pd.Timestamp) -> None:
    path = dhat_file()
    if path is None:
        return
    try:
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        rows = "".join(json.dumps({"delivery_utc": x.isoformat(), "d_hat": float(v), "gate": gate.isoformat(),
                                   "written_utc": now}) + "\n" for x, v in zip(t, d))
        with path.open("a") as f:
            f.write(rows)
    except Exception:
        pass


def remember(pred: pd.DataFrame, gate: pd.Timestamp | None = None) -> None:
    """Cache (and persist, when gate is given) the day's D̂; drop entries older than the bias window needs."""
    t = pd.to_datetime(pred["delivery_utc"], utc=True)
    d = pred["d_hat"].astype(float).to_numpy()
    _DHAT.update(zip(t, d))
    if gate is not None:
        persist(t, d, gate)
    old = t.min() - max(WINDOW, pd.Timedelta(days=HOUR_DAYS)) - pd.Timedelta(days=2)
    for k in [k for k in _DHAT if k < old]:
        del _DHAT[k]


def bias(spreads: pd.DataFrame, gate: pd.Timestamp, dhat: dict) -> tuple[float, int]:
    """(mean DA − D̂, n hours) over cached hours in [gate − WINDOW, gate) whose product ended by the gate.

    Also refreshes _HOUR_SHIFT (per-UTC-hour means over HOUR_DAYS) when HOUR_DAYS > 0."""
    _HOUR_SHIFT.clear()
    if "da" not in spreads.columns or not dhat:
        return float("nan"), 0
    if HOUR_DAYS > 0:
        _HOUR_SHIFT.update(hour_bias(spreads, gate, dhat, pd.Timedelta(days=HOUR_DAYS), HOUR_MIN))
    s = spreads[["delivery_utc", "da"]].dropna()
    t = pd.to_datetime(s["delivery_utc"], utc=True)
    keep = (t >= gate - WINDOW) & (t + pd.Timedelta(hours=1) <= gate)
    s = s[keep.to_numpy()].assign(t=t[keep]).drop_duplicates("t", keep="last")
    d = s["t"].map(dhat)
    ok = d.notna().to_numpy()
    if ok.sum() == 0:
        return float("nan"), 0
    return float(np.mean(s["da"].to_numpy(float)[ok] - d.to_numpy(float)[ok])), int(ok.sum())


def hour_bias(spreads: pd.DataFrame, gate: pd.Timestamp, dhat: dict, window: pd.Timedelta,
              min_n: int) -> dict[int, float]:
    """{UTC hour: mean DA − D̂} over cached hours in [gate − window, gate) ended by the gate, hours with ≥ min_n points."""
    s = spreads[["delivery_utc", "da"]].dropna()
    t = pd.to_datetime(s["delivery_utc"], utc=True)
    keep = (t >= gate - window) & (t + pd.Timedelta(hours=1) <= gate)
    s = s[keep.to_numpy()].assign(t=t[keep]).drop_duplicates("t", keep="last")
    s = s.assign(res=s["da"].astype(float) - s["t"].map(dhat)).dropna(subset=["res"])
    g = s.groupby(s["t"].dt.hour)["res"].agg(["mean", "size"])
    return {int(h): float(m) for h, m, k in zip(g.index, g["mean"], g["size"]) if k >= min_n and np.isfinite(m)}


def book(brief: dict[str, Any], pred: pd.DataFrame, shift: float) -> list[dict[str, Any]]:
    """strategy_v2r.decide's book with every limit priced off D̂ + shift (per-hour shift under HB, see HOUR_DAYS).

    shift == 0 means the caller fell back to plain D̂, so HB stays off then too."""
    lim = brief["order_constraints"]
    lo, hi = lim["price_floor_eur_mwh"], lim["price_cap_eur_mwh"]
    n = int(lim.get("max_orders_per_side_per_product") or 1)
    hourly = HOUR_DAYS > 0 and shift != 0.0
    orders = []
    for product, r in zip(brief["products"], pred.itertuples(index=False)):
        side = "buy" if r.s_hat > 0 else "sell"
        cap = float(lim.get(f"max_{side}_mw_per_product") or 0.0)
        sh = _HOUR_SHIFT.get(pd.to_datetime(product, utc=True).hour, shift) if hourly else shift
        for sd, price, vol in v2.ladder_for_product(product, r.s_hat, r.d_hat + sh, cap, n, lo, hi):
            orders.append({"delivery_utc": product, "side": sd, "price_eur_mwh": price, "volume_mw": vol})
    return orders


def decide(brief: dict[str, Any], spreads: pd.DataFrame) -> list[dict[str, Any]]:
    try:
        if not _loaded:
            load()
        gate = v2._gate(brief)
        pred = v2r.predict(brief, spreads)
        if pred is None:
            p2 = v2.predict(brief, spreads)  # v2r falls back to v2; same D̂, keep it for later days
            if p2 is not None:
                remember(p2, gate)
            return v2r.decide(brief, spreads)
        b, n = bias(spreads, gate, _DHAT)
        remember(pred, gate)
        if n < MIN_HOURS or not np.isfinite(b) or abs(b) > MAX_ABS_BIAS:
            return v2r.decide(brief, spreads)
        return book(brief, pred, b)
    except Exception:
        return v2.decide(brief, spreads)
