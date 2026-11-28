"""Hour-block lag-1 overlay and drift shift: the shared variant logic (pure, read-only on bot/).

All hours are UTC: the market tz in data/history/*/manifest.json is UTC, and bot/ keys everything on
delivery_utc (live pnl.jsonl "hour" is the UTC hour too).
Blocks: night 19–05, morning 06–09, solar 10–15, evening 16–18.

Variant = (w_ov, w_dr), the weight given to the block value over the daily one:
  pre(h)   = Ŝ_v2(h) + (1−w_ov)·ov_daily + w_ov·ov_block(h)
  Ŝ(h)     = pre(h) + (1−w_dr)·shift_daily + w_dr·shift_block(h)
ov_daily = γ0 + γ1·recent_y12 (bot/_v2r_core, unchanged). ov_block = the same OLS on v2's in-sample residual,
fitted separately on each block's training rows (same regressor y12: the only D−1 hours known at the gate are
00–11, so the evening block has no D−1 data of its own).
shift_daily = bot/_v2rb_core.shift (k 0.5, hl 10, cap 15, ≥ 5 days) on the variant's own pre-shift Ŝ store.
shift_block = the same EWMA run per block on the block's daily mean residual (a day counts for a block if it has
≥ len(block)−1 matched hours). If a block's history is too short it falls back to shift_daily.
base (0, 0) is exactly v2rs's Ŝ.
"""
from __future__ import annotations

from functools import lru_cache

import numpy as np
import pandas as pd

from bot import _v1_core as v1
from bot import _v2_core as core
from bot import _v2r_core as core_r
from bot import _v2rb_core as cb

BLOCKS = {"night": [19, 20, 21, 22, 23, 0, 1, 2, 3, 4, 5], "morning": [6, 7, 8, 9],
          "solar": [10, 11, 12, 13, 14, 15], "evening": [16, 17, 18]}
BLOCK_OF = np.array([next(b for b, hs in BLOCKS.items() if h in hs) for h in range(24)])
MIN_H = {b: len(hs) - 1 for b, hs in BLOCKS.items()}
VARIANTS = {"base": (0.0, 0.0), "a_lag": (1.0, 0.0), "b_drift": (0.0, 1.0), "c_both": (1.0, 1.0),
            "d_blend": (0.5, 0.5)}
K, HL, MIN_DAYS, CAP = 0.5, 10.0, 5, 15.0


@lru_cache(maxsize=16)
def block_gamma(cutoff_ns: int, extras: bool, lam: float) -> dict:
    """{block: (γ0, γ1)}: _v2r_core.fitted's overlay OLS, run per block (same rows, same v2 base fit)."""
    base = core.fitted(cutoff_ns, extras, lam)
    a, L = core.training_arrays(), core_r.history_lag()
    tr = (a["t"] < cutoff_ns) & np.isfinite(L).all(1)
    cols = [a["I_names"].index(n) for n in base["I_names"]]
    I = a["I"][tr][:, cols]
    s_struct = base["c"][0] + sum(base["c"][k + 1] * v1.ridge_predict(m, I) for k, m in enumerate(base["imb"]))
    s0 = v1.ridge_predict(base["final"], np.column_stack([a["F"][tr], s_struct]))
    res = a["s"][tr] - s0
    blk = BLOCK_OF[pd.DatetimeIndex(pd.to_datetime(a["t"][tr], utc=True)).hour]
    out = {}
    for b in BLOCKS:
        m = blk == b
        X = np.column_stack([np.ones(m.sum()), L[tr][m]])
        out[b] = np.linalg.lstsq(X, res[m], rcond=None)[0]
    return out


def ov_block(gb: dict, hours: np.ndarray, y12) -> np.ndarray:
    g = np.array([gb[b] for b in BLOCK_OF[np.asarray(hours, int)]])
    return g[:, 0] + g[:, 1] * np.asarray(y12, float)


def block_shift(spreads: pd.DataFrame, store: pd.Series, day: pd.Timestamp) -> dict:
    """{block: shift or None}: _v2rb_core.shift's EWMA on each block's daily mean residual (days ≤ D−2)."""
    sp = spreads.dropna(subset=["spread"])
    s = pd.Series(sp["spread"].to_numpy(float), index=pd.DatetimeIndex(pd.to_datetime(sp["delivery_utc"], utc=True)))
    last = day - pd.Timedelta(days=1)
    s = s[(s.index < last) & (s.index >= last - pd.Timedelta(days=120))]
    s = s[~s.index.duplicated(keep="last")]
    r = (s - store.reindex(s.index)).dropna()
    out = {b: None for b in BLOCKS}
    if r.empty:
        return out
    df = pd.DataFrame({"r": r.to_numpy(), "d": r.index.floor("D"), "b": BLOCK_OF[r.index.hour]})
    for b, g in df.groupby("b"):
        m = g.groupby("d")["r"].agg(["mean", "count"])
        m = m.loc[m["count"] >= MIN_H[b], "mean"]
        if len(m) < MIN_DAYS:
            continue
        w = 0.5 ** (((day - m.index) / pd.Timedelta(days=1)).to_numpy(float) / HL)
        out[b] = float(np.clip(K * np.sum(w * m.to_numpy()) / np.sum(w), -CAP, CAP))
    return out


def pre_shat(s_v2: np.ndarray, ov_d: np.ndarray, ov_b: np.ndarray, w_ov: float) -> np.ndarray:
    return s_v2 + (1 - w_ov) * ov_d + w_ov * ov_b


def final_shat(pre: np.ndarray, hours: np.ndarray, gs: pd.DataFrame, store: pd.Series, day: pd.Timestamp,
               w_dr: float) -> np.ndarray:
    sd = cb.shift(gs, store, day, K, HL, MIN_DAYS, CAP) if len(store) else None
    sd = 0.0 if sd is None else sd
    if w_dr == 0:
        return pre + sd
    sb = block_shift(gs, store, day) if len(store) else {}
    sbh = np.array([sd if sb.get(b) is None else sb[b] for b in BLOCK_OF[np.asarray(hours, int)]])
    return pre + (1 - w_dr) * sd + w_dr * sbh
