"""Fit gate-legal proxy strategies to rivals' published live daily PnL (20 MW, zero friction).

Gate for day D: known = D-1 hours 0-11 UTC + everything up to D-2. Proxy position pos[d,h] in [-1,1] x 20 MW,
PnL = 20 * sum_h pos * spread. Families:
  a  day sign of K = w1*sum(D-1 0-11) + sum(D-2 .. D-N)       (lag momentum, N days)
  b  a + sell threshold c: sign(K + c)                         (persistent sell skew)
  c  clip(b + beta*sign(hour bias_h)), hour bias = mean spread same hour over D-2..D-29
  d  c + gamma*sign(our live net energy) (our fundamental Ŝ as a proxy for 'fundamental' teams)
Fit by grid search on corr(team daily PnL, proxy PnL); report corr, R^2 (OLS y~proxy), slope, full-side day agreement.

  .venv/bin/python research/rival_proxy/fit_live.py
"""
from __future__ import annotations

import itertools
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from load import RIVALS, SHORT, hours, spread_matrix, teams  # noqa: E402

OUT = Path(__file__).resolve().parent / "out"


def features(M: pd.DataFrame, nd: int, w1: float) -> pd.Series:
    """K[d] = w1*sum(D-1 0-11) + sum over D-2..D-(nd+1) of daily sums (gate-legal)."""
    am = M.loc[:, :11].sum(axis=1).shift(1)
    full = M.sum(axis=1)
    k = w1 * am
    for j in range(2, nd + 2):
        k = k + full.shift(j)
    return k


def hour_bias(M: pd.DataFrame, win: int = 28) -> pd.DataFrame:
    return M.shift(2).rolling(win, min_periods=10).mean()


def pos_matrix(M, nd, w1, c, beta, hb, gamma=0.0, us=None):
    K = features(M, nd, w1)
    side = np.sign(K + c).fillna(0.0)
    P = pd.DataFrame(np.repeat(side.values[:, None], 24, axis=1), index=M.index, columns=M.columns)
    if beta:
        P = P + beta * np.sign(hb).fillna(0.0)
    if gamma and us is not None:
        P = P + gamma * np.sign(us.reindex_like(M)).fillna(0.0)
    return P.clip(-1, 1)


def score(y: pd.Series, x: pd.Series, full_mask=None, xside=None):
    m = y.notna() & x.notna()
    y, x = y[m], x[m]
    c = float(np.corrcoef(y, x)[0, 1]) if x.std() > 0 else 0.0
    A = np.c_[np.ones(len(x)), x]
    b, *_ = np.linalg.lstsq(A, y, rcond=None)
    r2 = 1 - ((y - A @ b) ** 2).sum() / ((y - y.mean()) ** 2).sum()
    return c, r2, b[1]


def main():
    P, H = teams(), hours()
    M = spread_matrix(H)
    us = H.pivot(index="day", columns="h", values="us_mwh")
    days = [d for d in M.index if d in P.index and P.loc[d, "settled"] == 24]
    M2 = M.copy()
    hb = hour_bias(M2)
    S = M.sum(axis=1)
    Y = P.loc[days]
    full_sell = 20 * (-S)
    grid = []
    for nd, w1, c in itertools.product([0, 1, 2, 4, 6, 13], [0.0, 1.0, 2.0], [-400, -200, -100, -50, 0, 50, 100, 1e9, -1e9]):
        if nd == 0 and w1 == 0 and abs(c) < 1e8:
            continue
        for beta in [0.0, 0.5, 1.0]:
            for gamma in [0.0, 0.5, 1.0]:
                X = pos_matrix(M, nd, w1, c, beta, hb, gamma, us)
                pnl = 20 * (X * M).sum(axis=1)
                grid.append(((nd, w1, c, beta, gamma), pnl.loc[days]))
    res = {}
    lines = [f"days {len(days)} {days[0]}..{days[-1]}  (live 20 MW)\n"]
    for team in RIVALS + ["bahnaci.cz"]:
        y = Y[team]
        # full-side days: |pnl - 20*S| or |pnl + 20*S| < 1% of 20*|S|
        fs = (abs(y - 20 * S.loc[days]) < 0.01 * 20 * S.loc[days].abs() + 50)
        fb = fs & (S.loc[days] > 0)
        fsell = (abs(y + 20 * S.loc[days]) < 0.01 * 20 * S.loc[days].abs() + 50)
        full_side = pd.Series(0, index=days)
        full_side[fsell] = -1
        full_side[fb] = 1
        best = {}
        for fam, cond in {"a": lambda p: p[2] == 0 and p[3] == 0 and p[4] == 0,
                          "b": lambda p: p[3] == 0 and p[4] == 0,
                          "c": lambda p: p[4] == 0,
                          "d": lambda p: True}.items():
            cands = [(score(y, x), p, x) for p, x in grid if cond(p)]
            (c, r2, sl), p, x = max(cands, key=lambda z: z[0][0])
            # side agreement on full-side days
            K = features(M, p[0], p[1]).loc[days] + p[2]
            fsd = full_side[full_side != 0]
            agree = float((np.sign(K.loc[fsd.index]) == fsd).mean()) if len(fsd) else float("nan")
            best[fam] = dict(params=dict(nd=p[0], w1=p[1], c=p[2], beta=p[3], gamma=p[4]), corr=round(c, 3),
                             r2=round(r2, 3), slope=round(sl, 3), agree_fullside=round(agree, 2),
                             proxy_total_k=round(x.sum() / 1e3, 1))
        res[SHORT[team]] = dict(total_k=round(y.sum() / 1e3, 1), n_full_sell=int((full_side == -1).sum()),
                                n_full_buy=int((full_side == 1).sum()), **best)
        lines.append(f"{SHORT[team]:9s} total {y.sum()/1e3:7.1f}k  fullsell {int((full_side==-1).sum())} fullbuy {int((full_side==1).sum())}")
        for fam, b in best.items():
            lines.append(f"   {fam}: corr {b['corr']:.3f} R2 {b['r2']:.3f} slope {b['slope']:.2f} agree {b['agree_fullside']}"
                         f"  proxy {b['proxy_total_k']}k  {b['params']}")
    # reference benchmarks
    for nm, x in [("full_sell", full_sell.loc[days]),
                  ("lag1_am", 20 * np.sign(M.loc[:, :11].sum(axis=1).shift(1)).loc[days] * S.loc[days])]:
        lines.append(f"bench {nm}: {x.sum()/1e3:.1f}k  corr " + " ".join(
            f"{SHORT[t]}={np.corrcoef(Y[t], x.fillna(0))[0,1]:.2f}" for t in RIVALS + ['bahnaci.cz']))
    OUT.mkdir(exist_ok=True)
    (OUT / "fit_live.json").write_text(json.dumps(res, indent=1))
    (OUT / "fit_live.txt").write_text("\n".join(lines))
    print("\n".join(lines))


if __name__ == "__main__":
    main()
