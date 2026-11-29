"""Stage 2 history gate: v2r / v2rb / v2rb + hourly extras (hourly_core.VARIANTS) on the dumped per-gate predictions,
settled with bot/_v2_backtest.clear_book (DA-curve clearing + realised self-impact), as research/drift_fix/hist_bt.py.

  nice -n 19 .venv/bin/python research/why_live/hourly/hist_eval.py --limits 60,180
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

from bot import backtest as bk  # noqa: E402
from bot import strategy_v2 as v2  # noqa: E402
from bot._v1_backtest import load_curves  # noqa: E402
from bot._v2_backtest import clear_book  # noqa: E402
from bot.impact import REALISED_K_IMBALANCE  # noqa: E402
import hourly_core as hc  # noqa: E402


def residual_matrix(P: pd.DataFrame) -> pd.DataFrame:
    r = P.assign(r=P["spread"] - P["s0"], d=P["t"].dt.floor("D"), h=P["t"].dt.hour).dropna(subset=["r"])
    return r.drop_duplicates("t", keep="last").pivot(index="d", columns="h", values="r").reindex(columns=range(24))


def level(M: pd.DataFrame, D: pd.Timestamp, k=0.5, hl=10.0, cap=15.0, min_days=5) -> float:
    """bot/_v2rb_core.shift on the residual matrix (days < D−1, ≥ 20 hours, 120-day window)."""
    S = M[(M.index >= D - pd.Timedelta(days=120)) & (M.index < D - pd.Timedelta(days=1))]
    S = S[S.notna().sum(axis=1) >= hc.MIN_HOURS]
    if len(S) < min_days:
        return 0.0
    w = 0.5 ** (((D - S.index) / pd.Timedelta(days=1)).to_numpy(float) / hl)
    return float(np.clip(k * np.sum(w * S.mean(axis=1).to_numpy()) / np.sum(w), -cap, cap))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limits", default="60,180")
    ap.add_argument("--out", type=Path, default=HERE / "out" / "hist_eval.parquet")
    a = ap.parse_args()
    limits = [float(x) for x in a.limits.split(",")]
    P = pd.concat([pd.read_parquet(f) for f in sorted((HERE / "out").glob("p_*.parquet"))], ignore_index=True)
    P["t"] = pd.to_datetime(P["t"], utc=True)
    M = residual_matrix(P)
    curves = load_curves(bk.newest_archive(bk.DEFAULT_HISTORY))
    rows, t0 = [], time.time()
    for day_str, g in P.groupby("day", sort=True):
        D = pd.Timestamp(day_str, tz="UTC")
        lv = level(M, D)
        ex = {"v2r": (np.zeros(24), 0.0), "v2rb": (np.zeros(24), lv)}
        ex |= {n: (hc.extras(M, D, *p), lv) for n, p in hc.VARIANTS.items()}
        for r in g.itertuples(index=False):
            cv = curves.get(r.t)
            if cv is None or not np.isfinite(r.realised):
                continue
            cache = {}
            for name, (e, l) in ex.items():
                s = r.s0 + l + e[r.t.hour]
                for L in limits:
                    lad = v2.ladder(s, r.d_hat, L, 1, -500.0, 4000.0)
                    key = (L, tuple(lad))
                    if key not in cache:
                        if not lad:
                            cache[key] = 0.0, 0.0
                        else:
                            base, p, fills = clear_book(*cv, lad)
                            net = float(sum(f * (1 if o[0] == "buy" else -1) for f, o in zip(fills, lad)))
                            cache[key] = net, net * (r.realised - REALISED_K_IMBALANCE * net - (r.da + p - base))
                    net, pnl = cache[key]
                    rows.append((name, day_str, r.t.hour, L, net, pnl))
    out = pd.DataFrame(rows, columns=["variant", "day", "hour", "mw", "net", "pnl"])
    out.to_parquet(a.out)
    print(f"{out['day'].nunique()} days, {time.time() - t0:.0f}s -> {a.out}")


if __name__ == "__main__":
    main()
