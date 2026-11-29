"""E3 shared: load the frame, re-clear books with per-hour caps (live H13 ladder, WEAK_S 13, n 10), paired stats."""
import pickle, sys
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path("/home/dev/projects/personal/second-foundation-quant")
sys.path.insert(0, str(ROOT))
from bot import strategy_v2rs as rs  # noqa: E402
from bot._v2_backtest import clear_book  # noqa: E402

K = 0.0195
LO, HI = -500.0, 4000.0
TUNE = ("2025-07-31", "2026-04-25")
HOLD = ("2026-04-26", "2099-01-01")
BLK = [(0, 5), (6, 9), (10, 15), (16, 19), (20, 23)]
BLKN = ["00-05", "06-09", "10-15", "16-19", "20-23"]


def blk(h):
    return next(i for i, (a, b) in enumerate(BLK) if a <= h <= b)


def load():
    recs = pickle.load(open("/tmp/r4_E3/hours.pkl", "rb"))
    H = pd.DataFrame([{k: v for k, v in r.items() if k not in ("p", "S", "D")} for r in recs])
    H["blk"] = H.hour.map(blk)
    return recs, H


def reclear(recs, cap, anchor="d"):
    """cap: array of per-hour caps (MW, 0 = no book). Returns net (signed MW), clearing price, ordered MW."""
    rs.WEAK_S = 13.0
    n = np.zeros(len(recs)); pc = np.zeros(len(recs)); q = np.zeros(len(recs))
    for j, r in enumerate(recs):
        c = float(cap[j])
        if c <= 0:
            pc[j] = np.nan; continue
        bk = rs.ladder(r["s"], float(r[anchor]), c, 10, LO, HI)
        if not bk:
            continue
        _, p, fb = clear_book(r["p"], r["S"], r["D"], bk)
        n[j] = float(sum(f if o[0] == "buy" else -f for o, f in zip(bk, fb))); pc[j] = p; q[j] = sum(o[2] for o in bk)
    return n, pc, q


def pnl(H, n, pc, k=K):
    return np.where(n != 0, n * (H.real.to_numpy() - k * (n - H.net_act.to_numpy()) - np.nan_to_num(pc)), 0.0)


def hac_t(x, L=None):
    x = np.asarray(x, float); n = len(x)
    if n < 3:
        return np.nan
    L = L if L is not None else int(np.floor(4 * (n / 100.0) ** (2.0 / 9.0)))
    e = x - x.mean(); g0 = e @ e / n
    v = g0 + 2 * sum((1 - l / (L + 1)) * (e[l:] @ e[:-l]) / n for l in range(1, L + 1))
    return float(x.mean() / np.sqrt(v / n)) if v > 0 else np.nan


def stats(H, dh, win):
    """dh: hourly Δ array aligned to H; win: (lo, hi) day strings. Daily paired stats."""
    m = (H.day >= win[0]) & (H.day <= win[1])
    d = pd.Series(dh[m.to_numpy()], index=H.day[m]).groupby(level=0).sum()
    mo = d.groupby(d.index.str[:7]).mean()
    return dict(n=len(d), mean=d.mean(), t=hac_t(d.to_numpy()), tot=d.sum(), ex5=d.sort_values().iloc[:-5].sum(),
                pos=(d > 0).mean(), months="".join("+" if v > 0 else ("-" if v < 0 else "0") for v in mo),
                mo=mo)
