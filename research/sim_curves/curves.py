"""Zero-team DA curve model reverse-engineered from history (pure functions; data loading in load_all()).

Structure (verified on 2023-24, see README.md):
- supply = renewables + thermal blocks.
  renewables: on-grid (0.1 EUR) steps in [-18.8, -0.4]; total MW == DA_WEIGHTS blend of provider forecasts (resid 12.6 MW).
  thermal: off-grid blocks, total MW == thermal_announced_mw exactly; price constant within a day; ~15 nuclear
  blocks at 8.5-9.3, CCGT blocks indexed to gas/0.55 + 0.37*co2, coal blocks to coal/0.40 + 0.85*co2,
  the rest ("other") drift slowly.
- demand = inflexible bid at 1200 (== mean of the 4 load forecasts, sd 49 MW) + elastic on-grid steps (~3.9 GW,
  hour profile, weighted mean price ~200).

predict_curve() builds day D's curve for one hour from a template hour (default: same hour of D-2, the latest
released zero-team day at the D gate), re-scaled by gate-legal forecasts and fuel quotes.
"""
from __future__ import annotations

import glob
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from bot.impact import clear  # noqa: E402

CAP = 1200.0
# renewables blend recovered by OLS (research/sim_curves/README.md §1): solar f1..f4, wind f1..f4
W_SOLAR = np.array([0.3657, 0.0692, 0.3773, 0.1879])
W_WIND = np.array([0.6642, 0.2121, 0.0536, 0.0700])


def fuel_costs(gas: float, coal: float, co2: float) -> tuple[float, float]:
    return gas / 0.55 + 0.37 * co2, coal / 0.40 + 0.85 * co2


@dataclass
class Hour:
    """One hour's curve split into components. Arrays are step prices / MW increments."""
    res_p: np.ndarray
    res_mw: np.ndarray
    th_p: np.ndarray
    th_mw: np.ndarray
    el_p: np.ndarray
    el_mw: np.ndarray
    cap_mw: float


def split(p: np.ndarray, S: np.ndarray, D: np.ndarray) -> Hour:
    dS = np.diff(S, prepend=0.0)
    dD = D - np.r_[D[1:], 0.0]
    on = np.abs(p * 10 - np.round(p * 10)) < 1e-6
    res = (dS > 1e-9) & on
    th = (dS > 1e-9) & ~on
    cap = (dD > 1e-9) & (p >= CAP - 1e-9)
    el = (dD > 1e-9) & ~cap
    return Hour(p[res], dS[res], p[th], dS[th], p[el], dD[el], float(dD[cap].sum()))


def assemble(h: Hour) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Rebuild cumulative curves on the union price grid (cap bucket at 1200)."""
    sp = np.r_[h.res_p, h.th_p]
    sm = np.r_[h.res_mw, h.th_mw]
    dp = np.r_[h.el_p, CAP]
    dm = np.r_[h.el_mw, h.cap_mw]
    grid = np.unique(np.r_[sp, dp])
    S = np.zeros(len(grid))
    np.add.at(S, np.searchsorted(grid, sp), sm)
    S = np.cumsum(S)
    Dinc = np.zeros(len(grid))
    np.add.at(Dinc, np.searchsorted(grid, dp), dm)
    D = np.cumsum(Dinc[::-1])[::-1]
    return grid, S, D


def classify_blocks(p_r: np.ndarray, p_r1: np.ndarray, costs_r, costs_r1, tol=2e-3) -> np.ndarray:
    """Fuel class per template block (0 same/other, 1 gas, 2 coal), from matching day r-1 -> r prices."""
    ref = np.sort(np.unique(np.round(p_r1, 6)))
    out = np.zeros(len(p_r), int)
    if len(ref) == 0:
        return out
    for k, ratio in ((1, costs_r1[0] / costs_r[0]), (2, costs_r1[1] / costs_r[1])):
        v = p_r * ratio
        j = np.clip(np.searchsorted(ref, v), 1, len(ref) - 1)
        d = np.minimum(np.abs(ref[j] - v), np.abs(ref[j - 1] - v))
        hit = (d < tol * np.abs(v)) & (out == 0) & (p_r > 30)
        # a gas hit that is also an unchanged price stays 'same' (ambiguous when the index barely moved)
        out[hit] = k
    return out


def predict_hour(t: Hour, fuel_cls: np.ndarray, cost_ratio: tuple[float, float], res_total: float,
                 th_total: float, cap_mw: float, el_scale: float = 1.0) -> Hour:
    """Template hour -> predicted hour: renewables scaled to res_total, thermal re-priced by fuel and scaled to
    th_total (outages assumed proportional), inflexible demand set to cap_mw, elastic demand kept (x el_scale)."""
    rs = res_total / t.res_mw.sum() if t.res_mw.sum() > 1 else 0.0
    res_mw = t.res_mw * rs if rs > 0 else np.array([res_total])
    res_p = t.res_p if rs > 0 else np.array([-9.0])
    th_p = t.th_p.copy()
    th_p[fuel_cls == 1] *= cost_ratio[0]
    th_p[fuel_cls == 2] *= cost_ratio[1]
    nuc = t.th_p < 30
    # outages: keep nuclear as in the template, scale the rest to match the announced total
    rest = t.th_mw[~nuc].sum()
    sc = max(0.0, (th_total - t.th_mw[nuc].sum()) / rest) if rest > 0 else 1.0
    th_mw = np.where(nuc, t.th_mw, t.th_mw * sc)
    return Hour(res_p, res_mw, th_p, th_mw, t.el_p, t.el_mw * el_scale, cap_mw)


def clear_hour(h: Hour) -> tuple[float, float]:
    g, S, D = assemble(h)
    return clear(g, S, D)


def slope_at(h: Hour, side: str, mw: float) -> float:
    """Price move (EUR/MWh, adverse) from adding a price-taking order of `mw` on `side`."""
    g, S, D = assemble(h)
    p0, _ = clear(g, S, D)
    if side == "buy":
        p1, _ = clear(g, S, D + mw)
        return p1 - p0
    p1, _ = clear(g, S + mw, D)
    return p0 - p1


# ---------------------------------------------------------------- data (I/O edge)

def hist_dir() -> Path:
    return next((ROOT / "data/history").iterdir())


def _load(cat: str) -> pd.DataFrame:
    return pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(str(hist_dir() / cat / "*.parquet")))],
                     ignore_index=True)


def load_all():
    c = _load("day_ahead_curves").sort_values(["delivery_utc", "price_eur_mwh"])
    hours = {}
    for t, g in c.groupby("delivery_utc", sort=True):
        hours[t] = split(g.price_eur_mwh.to_numpy(), g.cumulative_supply_mw.to_numpy(),
                         g.cumulative_demand_mw.to_numpy())
    ph = _load("prices_hourly").set_index("delivery_utc").sort_index()
    q = _load("commodity_quotes").sort_values("trade_date")
    return hours, ph, q


def fuel_at(q: pd.DataFrame, day: pd.Timestamp) -> tuple[float, float] | None:
    """Gate-legal fuel costs for delivery day (latest trade_date <= gate = day - 12 h)."""
    gate = day - pd.Timedelta(hours=12)
    x = q[(q.delivery_date == day) & (q.trade_date <= gate)].groupby("commodity").last().price
    if not {"gas", "coal", "co2"} <= set(x.index):
        return None
    return fuel_costs(x["gas"], x["coal"], x["co2"])


def forecasts_row(r: pd.Series) -> tuple[float, float]:
    s = np.array([r[f"solar_forecaster_{i}"] for i in range(1, 5)])
    w = np.array([r[f"wind_forecaster_{i}"] for i in range(1, 5)])
    ld = np.array([r[f"load_forecaster_{i}"] for i in range(1, 5)])
    return float(W_SOLAR @ s + W_WIND @ w), float(ld.mean())


def predict_day(hours: dict, ph: pd.DataFrame, fuel: dict, D: pd.Timestamp, lag: int = 2) -> dict:
    """Gate-legal predicted Hour per delivery hour of day D (template = day D-lag, block classes from D-lag-1).
    `fuel` maps day -> fuel_costs tuple (or None). Returns {} when the template or quotes are missing."""
    r, r1 = D - pd.Timedelta(days=lag), D - pd.Timedelta(days=lag + 1)
    if fuel.get(D) is None or fuel.get(r) is None or fuel.get(r1) is None:
        return {}
    cr = (fuel[D][0] / fuel[r][0], fuel[D][1] / fuel[r][1])
    tr = [hours.get(r + pd.Timedelta(hours=k)) for k in range(24)]
    tr1 = [hours.get(r1 + pd.Timedelta(hours=k)) for k in range(24)]
    if any(x is None for x in tr + tr1):
        return {}
    p_r1 = np.concatenate([x.th_p for x in tr1])
    out = {}
    for k in range(24):
        t = D + pd.Timedelta(hours=k)
        if t not in ph.index:
            continue
        row = ph.loc[t]
        res_f, load_f = forecasts_row(row)
        cls = classify_blocks(tr[k].th_p, p_r1, fuel[r], fuel[r1])
        out[t] = predict_hour(tr[k], cls, cr, res_f, float(row.thermal_announced_mw), load_f)
    return out
