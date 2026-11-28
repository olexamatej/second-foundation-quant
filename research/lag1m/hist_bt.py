"""Walk-forward history gate of v2rm candidates (extra lag-1 term on top of v2rb) vs v2rb.

Same engine and day loop as research/drift_fix/hist_bt.py (DA-curve clearing + realised self-impact,
known_spreads(gate) masking). Base Ŝ = Ŝ_v2r + v2rb drift shift (k 0.5, hl 10, cap 15). Candidates add an
increment on top of v2r's own γ1·am term (am = mean spread D−1 00–11 UTC, core_r.lag1_features):

  w{w}     Ŝ += w·(am − μ), μ = history mean of am (rows < gate)
  w{w}c0   Ŝ += w·am
  thr{T}   if |am| > T and sign(Ŝ) ≠ sign(am): Ŝ = −Ŝ (side follows am, size unchanged)
  *_agg20  candidate C on top: when |am| > 20 the ladder's limit goes to the cap (buy) / floor (sell), same MW

  nice -n 19 .venv/bin/python research/lag1m/hist_bt.py --start 2023-07-01 --end 2024-01-01 --out research/lag1m/out/h_a.parquet
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from bot import backtest as bk  # noqa: E402
from bot import _v2rb_core as cb  # noqa: E402
from bot import _v2r_core as core_r  # noqa: E402
from bot import strategy_v2 as v2  # noqa: E402
from bot import strategy_v2r as v2r  # noqa: E402
from bot._v1_backtest import load_curves  # noqa: E402
from bot._v2_backtest import clear_book  # noqa: E402
from bot.impact import REALISED_K_IMBALANCE  # noqa: E402

WS = (0.3, 0.5, 0.8, 1.0)


def increments(s: np.ndarray, am: float, mu: float) -> dict[str, np.ndarray]:
    out = {"v2rb": s}
    for w in WS:
        out[f"w{w}"] = s + w * (am - mu)
    out["w0.5c0"] = s + 0.5 * am
    for T in (10.0, 20.0):
        flip = (abs(am) > T) & (np.sign(s) != np.sign(am))
        out[f"thr{T:g}"] = np.where(flip, -s, s)
    return out


AGG = {"v2rb_agg20": "v2rb", "w0.5_agg20": "w0.5", "w1.0_agg20": "w1.0"}
AGG_T = 20.0


def aggressive(lad: list, lo: float, hi: float) -> list:
    return [(sd, hi if sd == "buy" else lo, v) for sd, _, v in lad]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limits", default="20,60,180")
    ap.add_argument("--start", default="2023-07-01")
    ap.add_argument("--end", default="2025-01-01")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    archive = bk.newest_archive(bk.DEFAULT_HISTORY)
    tz = json.loads((archive / "manifest.json").read_text()).get("market_tz", "UTC")
    prices, curves = bk.load_prices(archive), load_curves(archive)
    limits = [float(x) for x in a.limits.split(",")]
    start, end = pd.Timestamp(a.start, tz="UTC"), pd.Timestamp(a.end, tz="UTC")
    rows, t0, store = [], time.time(), {}
    for day_str, day in prices.groupby("delivery_day", sort=True):
        if not start <= day["delivery_utc"].iloc[0] < end or day["realised"].isna().all():
            continue
        gate = day["gate_utc"].iloc[0]
        known = bk.known_spreads(prices, gate)
        brief = bk.make_brief(day, tz, limits[0], -500.0, 4000.0, 1)
        try:
            pr = v2r.predict(brief, known)
        except Exception:
            pr = None
        if pr is None:
            continue
        D = pd.Timestamp(day_str, tz="UTC")
        shat = pd.Series(store, dtype=float)
        if len(shat):
            shat.index = pd.DatetimeIndex(shat.index)
        sh = cb.shift(known, shat, D, 0.5, 10.0, 5, 15.0) if len(shat) else None
        sh = 0.0 if sh is None else sh
        store.update(zip(pd.to_datetime(pr["delivery_utc"], utc=True), pr["s_hat"]))
        am_all = core_r.lag1_features(known, pd.Series([D - pd.Timedelta(days=k) for k in range(0, 400)]))
        am_all = am_all.groupby(am_all["delivery_utc"].dt.floor("D"))["recent_y12"].first()
        am = float(am_all.loc[D]) if D in am_all.index else np.nan
        if not np.isfinite(am):
            am = 0.0
        hist = am_all[am_all.index < D].dropna()
        mu = float(hist.mean()) if len(hist) else 0.0
        base = pr["s_hat"].to_numpy(float) + sh
        cands = increments(base, am, mu)
        cands |= {k: cands[b] for k, b in AGG.items()}
        by_t = day.set_index("delivery_utc")
        for i, (t, dh) in enumerate(zip(pd.to_datetime(pr["delivery_utc"], utc=True), pr["d_hat"])):
            r = by_t.loc[t]
            cv = curves.get(t)
            if cv is None or not np.isfinite(r["realised"]):
                continue
            for name, s in cands.items():
                for L in limits:
                    lad = v2.ladder(float(s[i]), dh, L, 1, -500.0, 4000.0)
                    if not lad:
                        continue
                    if name in AGG and abs(am) > AGG_T:
                        lad = aggressive(lad, -500.0, 4000.0)
                    b0, p, fills = clear_book(*cv, lad)
                    net = float(sum(f * (1 if o[0] == "buy" else -1) for f, o in zip(fills, lad)))
                    da = r["da"] + (p - b0)
                    realised = r["realised"] - REALISED_K_IMBALANCE * net
                    rows.append({"variant": name, "day": day_str, "hour": t.hour, "mw": L, "am": am, "mu": mu,
                                 "net": net, "pnl": net * (realised - da), "spread": r["spread"], "s_hat": float(s[i])})
    out = pd.DataFrame(rows)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    out.to_parquet(a.out)
    print(f"{out['day'].nunique()} days, {time.time() - t0:.0f}s -> {a.out}")


if __name__ == "__main__":
    main()
