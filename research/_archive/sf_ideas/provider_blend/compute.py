"""Walk-forward ê with exponential-decay row weights vs v2's pooled ê; writes ΔŜ per hour (see README).

  .venv/bin/python -I research/sf_ideas/provider_blend/compute.py [--hl 30] [--select]
--select: 2023-07..12 MSE of s_struct vs spread for pooled and HL ∈ {14,30,60,120} (pre-registered).
Without --select: writes out/dshat_hl<HL>.parquet (delivery_utc, d_shat) for 2023-07..2024-12.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))

from bot import _v1_core as v1  # noqa: E402
from bot import _v2_core as core  # noqa: E402
from bot import backtest as bk  # noqa: E402

LAM = 50.0
HLS = (14, 30, 60, 120)
DAY_NS = 86_400 * 10**9


def wridge_fit(X, y, w, lam):
    """bot/_v1_core.ridge_fit with row weights w (weighted μ/sd and normal equations)."""
    ws = w / w.sum()
    mu = ws @ X
    sd = np.sqrt(ws @ (X - mu) ** 2)
    sd[sd == 0] = 1.0
    is_dummy = np.all((X == 0) | (X == 1), axis=0)
    mu[is_dummy], sd[is_dummy] = 0.0, 1.0
    Z = (X - mu) / sd
    Zw = Z * w[:, None]
    return np.linalg.solve(Zw.T @ Z + lam * np.eye(Z.shape[1]), Zw.T @ y), mu, sd


def gates() -> pd.Series:
    px = bk.load_prices(bk.newest_archive(bk.DEFAULT_HISTORY))
    g = px.groupby("delivery_day").agg(gate=("gate_utc", "first"), t0=("delivery_utc", "first"))
    g = g[(g.t0 >= pd.Timestamp("2023-07-01", tz="UTC")) & (g.t0 < pd.Timestamp("2025-01-01", tz="UTC"))]
    return g


def run(hls, start, end):
    a = core.training_arrays()
    t, I, E, s = a["t"], a["I"], a["E"], a["s"]
    g = gates()
    g = g[(g.t0 >= pd.Timestamp(start, tz="UTC")) & (g.t0 < pd.Timestamp(end, tz="UTC"))]
    rows = []
    for day, r in g.iterrows():
        cut = int(pd.Timestamp(r.gate).value)
        lo = int(pd.Timestamp(day, tz="UTC").value) if False else int(r.t0.value)
        te = (t >= lo) & (t < lo + DAY_NS)
        if not te.any():
            continue
        m = core.fitted(cut, True, LAM)
        Ite = I[te]
        sp = m["c"][0] + sum(m["c"][k + 1] * v1.ridge_predict(mm, Ite) for k, mm in enumerate(m["imb"]))
        beta, mu, sd = m["final"]
        b = beta[-1] / sd[-1]
        tr = t < cut
        age = (cut - t[tr]) / DAY_NS
        out = {"delivery_utc": t[te], "spread": s[te], "s_pool": sp, "b": b}
        for hl in hls:
            w = 0.5 ** (age / hl)
            sd_ = m["c"][0] + sum(m["c"][k + 1] * ((Ite - mu_) / sd__) @ be
                                  for k, (be, mu_, sd__) in enumerate(wridge_fit(I[tr], E[tr, k], w, LAM)
                                                                      for k in range(E.shape[1])))
            out[f"s_hl{hl}"] = sd_
        rows.append(pd.DataFrame(out))
    return pd.concat(rows, ignore_index=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--hl", type=float)
    ap.add_argument("--select", action="store_true")
    a = ap.parse_args()
    (HERE / "out").mkdir(exist_ok=True)
    if a.select:
        d = run(HLS, "2023-07-01", "2024-01-01")
        cols = ["s_pool"] + [f"s_hl{h}" for h in HLS]
        mse = {c: float(((d[c] - d.spread) ** 2).mean()) for c in cols}
        print(f"2023-07..12, {len(d)} h, MSE(s_struct − spread):")
        for c, v in mse.items():
            print(f"  {c:8s} {v:9.2f}")
        return
    d = run((a.hl,), "2023-07-01", "2025-01-01")
    k = f"s_hl{a.hl:g}"
    d = d.rename(columns={f"s_hl{a.hl}": k})
    d["d_shat"] = d.b * (d[k] - d.s_pool)
    d["delivery_utc"] = pd.to_datetime(d.delivery_utc, utc=True)
    d.to_parquet(HERE / "out" / f"dshat_hl{a.hl:g}.parquet")
    for c in ("s_pool", k):
        print(f"{c}: MSE {((d[c] - d.spread) ** 2).mean():.2f} all, "
              f"2024-H2 {((d[c] - d.spread) ** 2)[d.delivery_utc >= pd.Timestamp('2024-07-01', tz='UTC')].mean():.2f}")
    print(d.d_shat.describe())


if __name__ == "__main__":
    main()
