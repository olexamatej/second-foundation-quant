"""Generalised v2rs split ladder + re-clear helpers. geo_book(...) with defaults == bot.strategy_v2rs.ladder (checked in
selfcheck())."""
import sys
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[3]; sys.path.insert(0, str(ROOT))
from bot import strategy_v2 as v2  # noqa: E402
from bot import strategy_v2rs as rs  # noqa: E402
from bot._v2_backtest import clear_book  # noqa: E402
LO, HI, K_SELF = -500.0, 4000.0, 0.0195
BLK = [(6, 9), (10, 15), (16, 19), (20, 23)]
BLKN = ["06-09", "10-15", "16-19", "20-23"]


def blk(h):
    return next(i for i, (a, b) in enumerate(BLK) if a <= h <= b)


def _tr(s, d, q, n, off, spc):
    if q <= 0 or n < 1:
        return []
    sgn = 1.0 if s > 0 else -1.0
    m = max(1, min(n, int(q // v2.MIN_TRANCHE_MW)))
    vol = np.floor(q / m * 1000) / 1000
    if vol <= 0:
        return []
    side = "buy" if sgn > 0 else "sell"
    return [(side, round(float(min(HI, max(LO, d + sgn * (abs(s) - spc * 2 * v2.K_REAL * (i - 0.5) * q / m + off)))), 2), float(vol))
            for i in range(1, m + 1)]


def geo_book(s, d, cap=60.0, n=10, off=20.0, weak_s=13.0, weak_off=10.0, frac=0.5, off_p=0.0, spc=1.0):
    if not (np.isfinite(s) and np.isfinite(d)) or s == 0:
        return []
    q = min(cap, abs(s) / (2 * v2.K_REAL))
    na = min(n, max(1, round(n * frac))) if frac > 0 else 0
    oa = weak_off if abs(s) < weak_s else off
    out = _tr(s, d, q * frac, na, oa, spc) if na else []
    if na < n and frac < 1:
        out += _tr(s, d, q * (1 - frac), n - na, off_p, spc)
    return out


def pnl(r, bk):
    _, pc, fb = clear_book(r["p"], r["S"], r["D"], bk)
    net = float(sum(f if o[0] == "buy" else -f for o, f in zip(bk, fb)))
    q = sum(o[2] for o in bk)
    return net, q, net * (r["real"] - K_SELF * (net - r["net_act"]) - pc), pc


def selfcheck():
    rng = np.random.default_rng(0)
    for _ in range(2000):
        s, d = rng.normal(0, 25), rng.normal(100, 40)
        a = rs.ladder(s, d, 60.0, 10, LO, HI); b = geo_book(s, d)
        assert a == b, (s, d, a, b)
    return True


def hac_t(x, lag=None):
    x = np.asarray(x, float); n = len(x)
    if n < 3:
        return np.nan
    lag = lag if lag is not None else int(np.floor(4 * (n / 100) ** (2 / 9)))
    e = x - x.mean(); g0 = e @ e / n; v = g0
    for k in range(1, lag + 1):
        v += 2 * (1 - k / (lag + 1)) * (e[k:] @ e[:-k]) / n
    return x.mean() / np.sqrt(v / n) if v > 0 else np.nan


def stats(dx: pd.Series):
    dx = dx.sort_index(); mo = dx.groupby(dx.index.str[:7]).sum()
    return dict(n=len(dx), d=dx.mean(), t=hac_t(dx.values), ex5=dx.sort_values().iloc[:-5].sum(), pos=(dx > 0).mean(),
                months="".join("+" if v > 0 else "-" for v in mo.values))
