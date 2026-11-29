"""Settle sizing rules on recorded v2 predictions with DA-curve + realised self-impact (= bot/_v2_backtest.py).

settle(pred, sizer, limit_mw, n) → per-hour frame: net MW, pnl with impact, pnl without impact (same fills at
base DA / realised), DA move. Sizers map the recorded frame to (s_eff, q) per hour; ladder prices come from
bot/strategy_v2.ladder logic with q given explicitly (bot/_v3_conf.ladder_q).
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bot import backtest as bk  # noqa: E402
from bot._v1_backtest import load_curves  # noqa: E402
from bot._v2_backtest import clear_book  # noqa: E402
from bot.impact import REALISED_K_IMBALANCE  # noqa: E402
from bot._v3_conf import ladder_q  # noqa: E402

_CURVES = None


def curves():
    global _CURVES
    if _CURVES is None:
        _CURVES = load_curves(bk.newest_archive(bk.DEFAULT_HISTORY))
    return _CURVES


def settle(pred: pd.DataFrame, s_eff: np.ndarray, q: np.ndarray, n: int, lo=-500.0, hi=4000.0) -> pd.DataFrame:
    cv = curves()
    out = np.zeros((len(pred), 5))
    for i, (t, d_hat, da, rl, se, qq) in enumerate(zip(pred["delivery_utc"], pred["d_hat"], pred["da"],
                                                         pred["realised"], s_eff, q)):
        ob = ladder_q(se, d_hat, qq, n, lo, hi)
        c = cv.get(t)
        if not ob or c is None or not np.isfinite(rl):
            continue
        base, p, fills = clear_book(*c, ob)
        net = sum(f if s == "buy" else -f for (s, _, _), f in zip(ob, fills))
        da2 = da + (p - base)
        rl2 = rl - REALISED_K_IMBALANCE * net
        out[i] = (net, net * (rl2 - da2), net * (rl - da), p - base, -REALISED_K_IMBALANCE * net)
    return pred[["delivery_utc", "delivery_day"]].assign(
        net=out[:, 0], pnl=out[:, 1], pnl_noimp=out[:, 2], da_move=out[:, 3], rl_move=out[:, 4])


def summary(h: pd.DataFrame, name: str = "") -> dict:
    d = h.groupby("delivery_day")["pnl"].sum()
    cum = d.cumsum()
    r = {"rule": name}
    for k, n in (("30d", 30), ("90d", 90), ("180d", 180), ("all", None)):
        r[k] = round((d if n is None else d.tail(n)).sum())
    r["sharpe"] = round(d.mean() / d.std() * np.sqrt(365), 2) if d.std() > 0 else 0.0
    r["maxdd"] = round((cum - cum.cummax()).min())
    r["hrs"] = int((h["net"].abs() > 1e-9).sum())
    r["mwh"] = round(h["net"].abs().sum())
    return r
