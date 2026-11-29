"""Shared panel + scoring harness for adaptive_buckets (pure functions; the only I/O is load_panel and curve reads).

    import sys; sys.path.insert(0, "<repo>/research/adaptive_buckets"); import lib
    P = lib.load_panel()
    q = lib.base_book(P)                       # proxy of the live book, clipped to the era cap
    d = lib.daily(P, lib.proxy_pnl(P, q, 0.0195))
    lib.stats(d[lib.era_of(P, d.index) == "r3"])

Panel columns: day, h, era, cap, y, da, n, S_pre, S_log, z, shape14, strategy, tilt_src, dtype, is_hol, dow (DATA.md).
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
PANEL = Path(os.environ.get("AB_PANEL", ROOT / "data/adaptive_buckets/panel.parquet"))  # AB_PANEL: fresh panel
K_REAL = 0.0195
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def load_panel(path: Path | str = PANEL) -> pd.DataFrame:
    """The hourly panel, sorted by (day, h), with a UTC delivery timestamp column t."""
    P = pd.read_parquet(path).sort_values(["day", "h"]).reset_index(drop=True)
    P["t"] = pd.to_datetime(P.day, utc=True) + pd.to_timedelta(P.h, unit="h")
    return P


def jump_weight(h) -> np.ndarray:
    h = np.asarray(h)
    return np.where(h < 12, 1.0, np.where(h < 18, 0.5, 0.0))


def base_book(df: pd.DataFrame, shape_mw: float = 2.0, jump_day: float = 80.0, jump_night: float = 40.0,
              beta: float = 0.025, k_real: float = K_REAL, cap: float | None = None, tilt=None) -> np.ndarray:
    """Proxy of the live book (bot/strategy.py, BUY_OFF none, no holiday load / R_hat blend).

    Day 06-23: q = β·S_pre/(2K) + shape_mw·shape14 + jump_day·z·w(h) + tilt;  night 00-05: q = jump_night·z + tilt.
    Missing shape14 / z count as 0 (the bot skips them). Clipped to ±cap (default: the row's era cap; hist 180).
    tilt: optional extra MW per row (array aligned with df), added before the clip."""
    h = df.h.to_numpy()
    z = np.nan_to_num(df.z.to_numpy(float))
    sh = np.nan_to_num(df.shape14.to_numpy(float))
    S = np.nan_to_num(df.S_pre.to_numpy(float))
    day = beta / (2 * k_real) * S + shape_mw * sh + jump_day * z * jump_weight(h)
    q = np.where(h < 6, jump_night * z, day)
    if tilt is not None:
        q = q + np.nan_to_num(np.asarray(tilt, float))
    c = df.cap.to_numpy(float) if cap is None else np.full(len(df), float(cap))
    return np.clip(q, -c, c)


def proxy_pnl(df: pd.DataFrame, q, k: float = K_REAL) -> np.ndarray:
    """Hourly proxy PnL q·(y + k·n) − k·q²: our logged net n's own impact removed, the book's impact added."""
    q = np.asarray(q, float)
    return q * (df.y.to_numpy() + k * df.n.to_numpy()) - k * q * q


def daily(df: pd.DataFrame, x) -> pd.Series:
    """Sum an hourly array over delivery days (index = day string)."""
    return pd.Series(np.asarray(x, float), index=df.index).groupby(df.day).sum()


def era_of(df: pd.DataFrame, days) -> np.ndarray:
    """Era label for each day in `days`."""
    m = df.groupby("day").era.first()
    return m.reindex(days).to_numpy()


def tstat(x: pd.Series) -> float:
    x = pd.Series(x).dropna()
    return float(x.mean() / x.std(ddof=1) * np.sqrt(len(x))) if len(x) > 2 and x.std() > 0 else np.nan


def stats(dd: pd.Series) -> dict:
    """Daily delta (index = day) -> n, mean, t, ex-top-5 mean, worst day, months +/− (by monthly mean)."""
    dd = pd.Series(dd).dropna()
    ex5 = dd.drop(dd.nlargest(5).index).mean() if len(dd) > 6 else np.nan
    mo = dd.groupby(pd.to_datetime(dd.index).to_period("M")).mean()
    return dict(n=len(dd), mean=float(dd.mean()) if len(dd) else np.nan, t=tstat(dd), ex5=float(ex5),
                worst=float(dd.min()) if len(dd) else np.nan, mpos=int((mo > 0).sum()), mneg=int((mo < 0).sum()))


def fmt(s: dict) -> str:
    return (f"{s['mean']:+7.0f} t{s['t']:+5.2f} ex5 {s['ex5']:+6.0f} worst {s['worst']:+7.0f} "
            f"m+{s['mpos']}/-{s['mneg']} n{s['n']}")


# ---------- curve re-clear (released DA curves; logic of research/live180_incr/incr.py) ----------
def reclear_da(df: pd.DataFrame, books: dict[str, np.ndarray]) -> tuple[dict[str, np.ndarray], np.ndarray, set]:
    """Re-clear each book on the released curves. Our logged net n is removed as a price taker, the book q added as one.

    Returns ({book: DA' per row, NaN without a curve}, DA of the untouched curve per row, set of days with all 24 h)."""
    from bot.impact import clear
    from research.live180_incr.incr import _curves

    out = {b: np.full(len(df), np.nan) for b in books}
    base = np.full(len(df), np.nan)
    pos = {ix: i for i, ix in enumerate(df.index)}
    for ds, g in df.groupby("day"):
        cv = _curves(ds)
        if cv is None:
            continue
        for ix, t, nu in zip(g.index, g.t, g.n):
            if t not in cv:
                continue
            i = pos[ix]
            p, s, d = cv[t]
            base[i] = clear(p, s, d)[0]
            s0, d0 = (s, d - nu) if nu > 0 else (s + nu, d)
            for b, q in books.items():
                qq = q[i]
                out[b][i] = clear(p, s0, d0 + qq)[0] if qq > 0 else clear(p, s0 - qq, d0)[0]
    full = pd.Series(np.isfinite(base), index=df.index).groupby(df.day).all()
    return out, base, set(full[full].index)


def reclear_pnl(df: pd.DataFrame, q, da2, k: float = K_REAL) -> np.ndarray:
    """Hourly re-clear PnL q·(DA + y − DA' + k·n − k·q); 0 where q = 0, NaN where no curve."""
    q = np.asarray(q, float)
    v = q * (df.da.to_numpy() + df.y.to_numpy() - np.asarray(da2) + k * df.n.to_numpy()) - k * q * q
    return np.where(q == 0, 0.0, v)
