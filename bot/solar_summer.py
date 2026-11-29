"""Summer solar R_hat shift. Research candidate, OFF unless SF_SOLAR_SUMMER > 0.

Two gate-known summer daylight terms predict the spread left over after a per-hour 5-day-half-life spread bias
(research/summer28_solar/README.md):
  f_anom = dav(D,h) - EWMA_5d(dav(., h))    solar forecasts are under-dispersed: sunnier-than-usual days come out
                                            sunnier still, so realised price falls below DA (sell).
  f_prov = shat(D,h) - EWMA_5d(shat(., h))  shat = PROV_BETA . (p_i - dav): live provider 1 beats the DA view and
                                            provider 3 is anti-informative (live summers 2025-27 only; not in archive).
shift_EUR(h) = GAIN * clip(COEF_ANOM * f_anom + COEF_PROV * f_prov, +-CLIP), for months 4-9, hours 05-18 UTC and
dav > 500 MW; 0 elsewhere. Add to R_hat before the ladder. Rollback: SF_SOLAR_SUMMER=0 (default).

History: the dav and shat per (day, hour) of each brief are persisted to HIST_LOG (30 days). Cold start seeds from
the read-only live.sqlite3 briefs if present; with fewer than MIN_DAYS prior days the shift is 0.
"""

from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from bot.features import DA_WEIGHTS, PROVIDERS

ROOT = Path(__file__).resolve().parents[1]
GAIN = float(os.environ.get("SF_SOLAR_SUMMER", "0"))
PROV_BETA = np.array([0.217, 0.092, -0.254, 0.052])
COEF_ANOM = -0.00399
COEF_PROV = -0.00852
CLIP = 15.0
MONTHS = frozenset(range(4, 10))
HOURS = frozenset(range(5, 19))
MIN_DAV = 500.0
HL_DAYS = 5.0
MIN_DAYS = 7
KEEP_DAYS = 30
HIST_LOG = ROOT / "runs" / "live" / "solar_summer_hist.json"
DB = ROOT / "data" / "market_index" / "live.sqlite3"


def _rows(brief: dict[str, Any]) -> list[dict[str, Any]]:
    rows = brief.get("outlook") or []
    if isinstance(rows, dict):
        rows = rows.get("rows") or rows.get("data") or []
    return rows


def hourly_view(brief: dict[str, Any]) -> dict[int, tuple[float, float]]:
    """UTC hour -> (dav, shat) from the brief's solar provider outlook (15-min rows averaged to the hour)."""
    acc: dict[int, list[np.ndarray]] = {}
    for r in _rows(brief):
        key = r.get("delivery_utc") or r.get("delivery_start")
        vals = [r.get(f"solar_{p}") for p in PROVIDERS]
        if key is None or not all(isinstance(v, (int, float)) and np.isfinite(v) for v in vals):
            continue
        acc.setdefault(int(pd.Timestamp(key).tz_convert("UTC").hour), []).append(np.array(vals, float))
    out = {}
    w = np.asarray(DA_WEIGHTS["solar"], float)
    for h, vs in acc.items():
        p = np.mean(vs, axis=0)
        dav = float(p @ w)
        out[h] = (dav, float(PROV_BETA @ (p - dav)))
    return out


def _load() -> dict[str, dict[str, list[float]]]:
    try:
        return json.loads(HIST_LOG.read_text())
    except (OSError, ValueError):
        return {}


def _seed(day: str, hist: dict[str, dict[str, list[float]]]) -> None:
    if not DB.exists():
        return
    lo = str((pd.Timestamp(day) - pd.Timedelta(days=KEEP_DAYS)).date())
    try:
        con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=1.0)
        try:
            rows = con.execute(
                "SELECT delivery_day, payload_json FROM briefs WHERE delivery_day >= ? AND delivery_day < ?",
                (lo, day),
            ).fetchall()
        finally:
            con.close()
    except sqlite3.Error:
        return
    for d, payload in rows:
        try:
            view = hourly_view(json.loads(payload))
        except (ValueError, TypeError):
            continue
        if view:
            hist.setdefault(str(d)[:10], {str(h): list(v) for h, v in view.items()})


def _ewma(values: list[tuple[float, float]]) -> float:
    """values = [(age_days >= 1, x)], pandas ewm(halflife=HL_DAYS, adjust=True) on the daily series."""
    w = np.array([0.5 ** ((a - 1.0) / HL_DAYS) for a, _ in values])
    x = np.array([v for _, v in values])
    return float(np.sum(w * x) / np.sum(w))


def shift_eur(brief: dict[str, Any], times: list[pd.Timestamp], store: bool = False,
              gain: float | None = None) -> np.ndarray:
    """EUR/MWh shift per product time, aligned with `times`. Zero when off, out of season or without history."""
    g = GAIN if gain is None else float(gain)
    out = np.zeros(len(times))
    try:
        day = str(brief.get("delivery_day"))[:10]
        view = hourly_view(brief)
        hist = _load()
        if sum(1 for d in hist if d < day) < MIN_DAYS:
            _seed(day, hist)
        if store and view:
            hist[day] = {str(h): list(v) for h, v in view.items()}
            keep = dict(sorted(hist.items())[-KEEP_DAYS:])
            HIST_LOG.parent.mkdir(parents=True, exist_ok=True)
            tmp = HIST_LOG.with_suffix(".tmp")
            tmp.write_text(json.dumps(keep))
            tmp.replace(HIST_LOG)
        if g == 0.0 or int(day[5:7]) not in MONTHS:
            return out
        d0 = pd.Timestamp(day)
        prior = sorted((d for d in hist if d < day), reverse=True)
        for i, t in enumerate(times):
            h = int(t.hour)
            if h not in HOURS or h not in view or view[h][0] <= MIN_DAV:
                continue
            past = [((d0 - pd.Timestamp(d)).days, hist[d][str(h)]) for d in prior if str(h) in hist[d]]
            past = [(a, v) for a, v in past if 1 <= a <= KEEP_DAYS]
            if len(past) < MIN_DAYS:
                continue
            dav_ew = _ewma([(a, v[0]) for a, v in past])
            shat_ew = _ewma([(a, v[1]) for a, v in past])
            s = COEF_ANOM * (view[h][0] - dav_ew) + COEF_PROV * (view[h][1] - shat_ew)
            out[i] = g * float(np.clip(s, -CLIP, CLIP))
    except Exception as exc:  # never break the live book
        print(f"solar_summer off: {type(exc).__name__}: {exc}", flush=True)
        return np.zeros(len(times))
    return out
