"""History walk-forward for the hour-block variants (engine = research/aggr/h3/hist.py: v2r.predict per gate,
DA-curve clearing via _v2_backtest.clear_book, realised self-impact REALISED_K_IMBALANCE), plus v2rd's D̂ bias from
the engine's own D̂ store, so base = v2rs. Each variant keeps its own pre-shift Ŝ store for the drift shift.
A 20-day warm-up before --start fills the stores; only days ≥ --start are written.
  nice .venv/bin/python research/hour_block/hist.py --start 2023-07-01 --end 2024-01-01 --out research/hour_block/out/h_a.parquet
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
sys.path.insert(0, str(Path(__file__).parent))

from bot import _v2_core as core  # noqa: E402
from bot import _v2r_core as core_r  # noqa: E402
from bot import backtest as bk  # noqa: E402
from bot import strategy_v2 as v2  # noqa: E402
from bot import strategy_v2r as v2r  # noqa: E402
from bot import strategy_v2rd as v2rd  # noqa: E402
from bot import strategy_v2rs as v2rs  # noqa: E402
from bot._v1_backtest import load_curves  # noqa: E402
from bot._v2_backtest import clear_book  # noqa: E402
from bot.impact import REALISED_K_IMBALANCE  # noqa: E402
import hb  # noqa: E402

CFGS = [(20.0, 1, v2.ladder), (60.0, 10, v2rs.ladder), (180.0, 10, v2rs.ladder)]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--start"); ap.add_argument("--end"); ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    archive = bk.newest_archive(bk.DEFAULT_HISTORY)
    tz = json.loads((archive / "manifest.json").read_text()).get("market_tz", "UTC")
    prices, curves = bk.load_prices(archive), load_curves(archive)
    start, end = pd.Timestamp(a.start, tz="UTC"), pd.Timestamp(a.end, tz="UTC")
    warm = start - pd.Timedelta(days=20)
    t_end = int(core.training_arrays()["t"].max()) + 1
    stores = {v: {} for v in hb.VARIANTS}
    dhat: dict = {}
    rows, t0 = [], time.time()
    for day_str, day in prices.groupby("delivery_day", sort=True):
        t_first = day["delivery_utc"].iloc[0]
        if not warm <= t_first < end or day["realised"].isna().all():
            continue
        gate = day["gate_utc"].iloc[0]
        known = bk.known_spreads(prices, gate)
        brief = bk.make_brief(day, tz, 20.0, -500.0, 4000.0, 1)
        try:
            pr = v2r.predict(brief, known)
        except Exception:
            pr = None
        if pr is None:
            continue
        D = pd.Timestamp(day_str, tz="UTC")
        tt = pd.DatetimeIndex(pd.to_datetime(pr["delivery_utc"], utc=True))
        hours = tt.hour.to_numpy()
        s_v2 = pr["s_v2"].to_numpy(float)
        ov_d = pr["s_hat"].to_numpy(float) - s_v2
        y12 = float(core_r.lag1_features(known, pd.Series([D]))["recent_y12"].iloc[0])
        cutoff = min(int(gate.value), t_end)
        # extras flag = the fit whose daily overlay reproduces v2r's
        ex = min((False, True), key=lambda e: abs(np.dot(core_r.fitted(cutoff, e, v2.LAM)["gamma"], [1, y12]) - ov_d[0]))
        ov_b = hb.ov_block(hb.block_gamma(cutoff, ex, v2.LAM), hours, y12)
        # v2rd bias: mean(DA − D̂) over ended products in [gate−7d, gate)
        kd = prices[(prices["end_utc"] <= gate) & (prices["end_utc"] > gate - pd.Timedelta(days=8))]
        b, nb = v2rd.bias(kd[["delivery_utc", "da"]], gate, dhat)
        b_eff = b if (nb >= v2rd.MIN_HOURS and np.isfinite(b) and abs(b) <= v2rd.MAX_ABS_BIAS) else 0.0
        dhat.update(zip(tt, pr["d_hat"].to_numpy(float)))
        S = {}
        for v, (wo, wd) in hb.VARIANTS.items():
            pre = hb.pre_shat(s_v2, ov_d, ov_b, wo)
            st = pd.Series(stores[v], dtype=float)
            if len(st):
                st.index = pd.DatetimeIndex(st.index)
            S[v] = hb.final_shat(pre, hours, known, st, D, wd)
            stores[v].update(zip(tt, pre))
        if t_first < start:
            continue
        by_t = day.set_index("delivery_utc")
        for i, (t, dh) in enumerate(zip(tt, pr["d_hat"].to_numpy(float))):
            r = by_t.loc[t]
            cv = curves.get(t)
            if cv is None or not np.isfinite(r["realised"]):
                continue
            for v in hb.VARIANTS:
                sv = S[v][i]
                for L, n, fn in CFGS:
                    lad = fn(sv, dh + b_eff, L, n, -500.0, 4000.0) if np.isfinite(sv) and sv != 0 else []
                    if lad:
                        sg = 1.0 if sv > 0 else -1.0
                        lad = sorted(lad, key=lambda o: -sg * o[1])
                        base, p, fills = clear_book(*cv, lad)
                        net = float(sum(f * (1 if o[0] == "buy" else -1) for f, o in zip(fills, lad)))
                        da = r["da"] + (p - base)
                        pnl = net * (r["realised"] - REALISED_K_IMBALANCE * net - da)
                    else:
                        net = pnl = 0.0
                    rows.append({"variant": v, "day": day_str, "hour": int(t.hour), "mw": L, "net": net,
                                 "pnl": pnl, "spread": r["spread"], "s": sv})
    out = pd.DataFrame(rows)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    out.to_parquet(a.out)
    print(f"{out['day'].nunique()} days, {time.time() - t0:.0f}s -> {a.out}")


if __name__ == "__main__":
    main()
