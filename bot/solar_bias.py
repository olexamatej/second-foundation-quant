"""C2_12 summer solar-bias leg (research/s_c2_reclear, exact curve re-clear PASS_A on summers 2026 and 2027).

For delivery day D in months 4-9:
  b3  = mean over calendar days D-4..D-2 of [mean_{08-15 UTC} realised solar - mean_{08-15 UTC} solar DA view] in GW
        (all three days required, else no leg). The DA view is the DA_WEIGHTS blend of the opening outlook.
  w_h = dav(D,h) / max(max_{08-15} dav(D,.), 0.3 GW) if dav(D,h) >= 0.3 GW else 0
  leg = clip(-GAIN * b3 * w_h, +-CAP) MW at 180 MW, scaled by cap/180.
The leg is a market-order increment over the book, netted into one non-crossing ladder by bot.strategy.

Realised solar is not in the brief. The bot already fetches the released round data (latest published day and two
predecessors) and passes it to run.merge_live; tap() wraps that function once to persist the 08-15 UTC daily means
into HIST_LOG. Cold start seeds from read-only live.sqlite3 releases when present.
"""

from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from bot.features import DA_WEIGHTS, PROVIDERS

ROOT = Path(__file__).resolve().parents[1]
HIST_LOG = ROOT / "runs" / "live" / "solar_bias_hist.json"
DB = ROOT / "data" / "market_index" / "live.sqlite3"
MONTHS = frozenset(range(4, 10))
HOURS = range(8, 16)
CAP = 60.0
MIN_DAV_GW = 0.3
KEEP_DAYS = 30
_W = np.asarray(DA_WEIGHTS["solar"], float)


def _dav(row: dict[str, Any]) -> float | None:
    vals = [row.get(f"solar_{p}") for p in PROVIDERS]
    if not all(isinstance(v, (int, float)) and np.isfinite(v) for v in vals):
        return None
    return float(np.asarray(vals, float) @ _W)


def _hour(row: dict[str, Any]) -> pd.Timestamp:
    return pd.Timestamp(row.get("delivery_start") or row.get("delivery_utc")).tz_convert("UTC")


def daily_errors(data: dict[str, Any]) -> dict[str, list[float]]:
    """day -> [mean realised 08-15 MW, mean DA view 08-15 MW] for days with all 8 hours realised."""
    dav: dict[pd.Timestamp, float] = {}
    for r in data.get("outlook") or []:
        v = _dav(r)
        if v is not None:
            dav[_hour(r).floor("h")] = v
    acc: dict[str, list[tuple[float, float]]] = {}
    for r in data.get("realised_fundamentals") or []:
        t = _hour(r).floor("h")
        s = r.get("solar_mw")
        if not r.get("realised_available") or t.hour not in HOURS or t not in dav:
            continue
        if isinstance(s, (int, float)) and np.isfinite(s):
            acc.setdefault(str(t.date()), []).append((float(s), dav[t]))
    return {d: [float(np.mean([a for a, _ in v])), float(np.mean([b for _, b in v]))]
            for d, v in acc.items() if len(v) == len(HOURS)}


def _load() -> dict[str, list[float]]:
    try:
        return json.loads(HIST_LOG.read_text())
    except (OSError, ValueError):
        return {}


def record(data: dict[str, Any]) -> None:
    try:
        new = daily_errors(data)
        if not new:
            return
        hist = _load()
        hist.update(new)
        keep = dict(sorted(hist.items())[-KEEP_DAYS:])
        HIST_LOG.parent.mkdir(parents=True, exist_ok=True)
        tmp = HIST_LOG.with_suffix(".tmp")
        tmp.write_text(json.dumps(keep))
        tmp.replace(HIST_LOG)
    except Exception as exc:
        print(f"solar_bias record: {type(exc).__name__}: {exc}", flush=True)


def _seed(day: str) -> None:
    if not DB.exists():
        return
    lo = str((pd.Timestamp(day) - pd.Timedelta(days=6)).date())
    try:
        con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=1.0)
        try:
            rows = con.execute(
                "SELECT payload_json FROM releases WHERE delivery_day >= ? AND delivery_day < ? "
                "AND available AND complete AND voided_by IS NULL ORDER BY delivery_day, id",
                (lo, day),
            ).fetchall()
        finally:
            con.close()
    except sqlite3.Error:
        return
    for (payload,) in rows:
        try:
            record(json.loads(payload))
        except (ValueError, TypeError):
            continue


def tap() -> None:
    """Wrap run.merge_live once so every round's released data is recorded (idempotent across strategy reloads)."""
    main = sys.modules.get("__main__")
    fn = getattr(main, "merge_live", None)
    if fn is None or getattr(fn, "_solar_bias_tap", False):
        return

    def merge_live(spreads, data):
        record(data)
        return fn(spreads, data)

    merge_live._solar_bias_tap = True
    main.merge_live = merge_live


def legs(brief: dict[str, Any], gain: float) -> dict[Any, float]:
    """Product -> leg MW (+ buy, - sell). Empty when off, out of season, or without D-4..D-2 history."""
    try:
        day = str(brief.get("delivery_day"))[:10]
        if gain <= 0 or int(day[5:7]) not in MONTHS:
            return {}
        d0 = pd.Timestamp(day)
        need = [str((d0 - pd.Timedelta(days=k)).date()) for k in (4, 3, 2)]
        hist = _load()
        if not all(d in hist for d in need):
            _seed(day)
            hist = _load()
        if not all(d in hist for d in need):
            return {}
        b3 = float(np.mean([hist[d][0] - hist[d][1] for d in need])) / 1000.0
        dav = {_hour(r).floor("h"): _dav(r) for r in (brief.get("outlook") or [])}
        dav_gw = {t: v / 1000.0 for t, v in dav.items() if v is not None}
        peak = max((v for t, v in dav_gw.items() if t.hour in HOURS), default=0.0)
        lim = brief["order_constraints"]
        scale = float(lim.get("max_buy_mw_per_product") or 0.0) / 180.0
        out = {}
        for product in brief["products"]:
            v = dav_gw.get(pd.Timestamp(product).tz_convert("UTC").floor("h"))
            if v is None or v < MIN_DAV_GW:
                continue
            leg = float(np.clip(-gain * b3 * v / max(peak, MIN_DAV_GW), -CAP, CAP)) * scale
            if abs(leg) >= 1.0:
                out[product] = leg
        print(f"solar_bias: b3={b3:+.3f} GW peak={peak:.1f} GW legs={len(out)} "
              f"max|leg|={max((abs(x) for x in out.values()), default=0.0):.1f} MW", flush=True)
        return out
    except Exception as exc:  # never break the live book
        print(f"solar_bias off: {type(exc).__name__}: {exc}", flush=True)
        return {}
