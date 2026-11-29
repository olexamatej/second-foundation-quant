"""Gate backtest of v2 and v2r at several MW limits, per-order output (bot/_v2_backtest.py engine).

Same day loop, briefs, known_spreads(gate) (products ended by the gate: D−1 00–11 known, 12–23 not) and DA-curve
clearing + realised self-impact as bot/_v2_backtest.run. Both strategies share _v2_core's per-gate fit cache.

  nice -n 19 .venv/bin/python research/lag1/bt.py --start 2023-07-01 --end 2024-01-01 --out research/lag1/out/a.parquet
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
from bot._v1_backtest import load_curves  # noqa: E402
from bot._v2_backtest import clear_book  # noqa: E402
from bot.impact import REALISED_K_IMBALANCE  # noqa: E402
from bot.run import clip  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limits", default="20,60,180")
    ap.add_argument("--start", default="2023-07-01")
    ap.add_argument("--end", default="2100-01-01")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    from bot import strategy_v2, strategy_v2r
    archive = bk.newest_archive(bk.DEFAULT_HISTORY)
    tz = json.loads((archive / "manifest.json").read_text()).get("market_tz", "UTC")
    prices, curves = bk.load_prices(archive), load_curves(archive)
    limits = [float(x) for x in a.limits.split(",")]
    start, end = pd.Timestamp(a.start, tz="UTC"), pd.Timestamp(a.end, tz="UTC")
    rows, t0 = [], time.time()
    dhat: dict = {}
    da_of = dict(zip(prices["delivery_utc"], prices["da"]))

    def book(pr, brief, bias, market):
        """v2's ladder on v2r's Ŝ with D̂ + bias; market=True: price-taker (buy at cap / sell at floor)."""
        lim = brief["order_constraints"]
        lo, hi = lim["price_floor_eur_mwh"], lim["price_cap_eur_mwh"]
        out = []
        for product, r in zip(brief["products"], pr.itertuples(index=False)):
            for sd, price, vol in strategy_v2.ladder(r.s_hat, r.d_hat + bias, lim["max_buy_mw_per_product"], 1, lo, hi):
                if market:
                    price = hi if sd == "buy" else lo
                out.append({"delivery_utc": product, "side": sd, "price_eur_mwh": price, "volume_mw": vol})
        return out

    for day_str, day in prices.groupby("delivery_day", sort=True):
        if not start <= day["delivery_utc"].iloc[0] < end or day["realised"].isna().all():
            continue
        gate = day["gate_utc"].iloc[0]
        known = bk.known_spreads(prices, gate)
        by_t = day.set_index("delivery_utc")
        try:
            pr = strategy_v2r.predict(bk.make_brief(day, tz, limits[0], -500.0, 4000.0, 1), known)
        except Exception:
            pr = None
        fallback = pr is None
        # D̂ bias known at gate: mean(DA − D̂) over the last 7 days' hours that ended by the gate
        if pr is not None:
            dhat.update(zip(pd.to_datetime(pr["delivery_utc"], utc=True), pr["d_hat"]))
        past = [(t, v) for t, v in dhat.items() if gate - pd.Timedelta(days=7) <= t and t + pd.Timedelta(hours=1) <= gate]
        bias = float(np.mean([da_of[t] - v for t, v in past if t in da_of])) if len(past) >= 12 else 0.0
        variants = {"v2": strategy_v2.decide, "v2r": strategy_v2r.decide}
        if pr is not None:
            variants["v2r_dadj"] = lambda b, k, pr=pr, bias=bias: book(pr, b, bias, False)
            variants["v2r_mkt"] = lambda b, k, pr=pr: book(pr, b, 0.0, True)
        for mw, (name, decide) in [(mw, kv) for mw in limits for kv in variants.items()]:
            brief = bk.make_brief(day, tz, mw, -500.0, 4000.0, 1)
            orders = clip(decide(brief, known), brief["order_constraints"], set(brief["products"]))
            for o in orders:
                t = pd.Timestamp(o.delivery_utc)
                r = by_t.loc[t]
                cv = curves.get(t)
                if cv is None or not np.isfinite(r["realised"]):
                    continue
                base, p, fills = clear_book(*cv, [(o.side, o.price_eur_mwh, o.volume_mw)])
                net = fills[0] * (1 if o.side == "buy" else -1)
                da = r["da"] + (p - base)
                realised = r["realised"] - REALISED_K_IMBALANCE * net
                rows.append({"strategy": name, "day": day_str, "hour": t.hour, "mw": mw, "side": o.side, "vol": o.volume_mw,
                             "net": net, "pnl": net * (realised - da), "spread": r["spread"],
                             "fallback": fallback, "bias": bias})
    out = pd.DataFrame(rows)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    out.to_parquet(a.out)
    print(f"{out['day'].nunique()} days, {time.time() - t0:.0f}s -> {a.out}")


if __name__ == "__main__":
    main()
