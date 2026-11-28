"""Gate engine: bot/backtest.py's day loop and briefs, settled on the zero-team DA curves with our impact.

Every order of a product is inserted into that hour's DA step curves together; the auction re-clears
(bot/impact.clear, buyer-step rule), orders at the clearing price fill pro rata. Our net fill also moves the
realised price against us by REALISED_K_IMBALANCE per MW. PnL = net MW × (realised' − DA').

  uv run python bot/_v2_backtest.py --strategy bot.strategy_v2:decide --limit-mw 20 --max-orders 1
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bot import backtest as bk  # noqa: E402
from bot.impact import REALISED_K_IMBALANCE, _insert_level, clear  # noqa: E402
from bot.run import clip  # noqa: E402
from bot._v1_backtest import load_curves  # noqa: E402


def clear_book(price, supply, demand, orders) -> tuple[float, float, np.ndarray]:
    """(base clearing price, clearing price with our orders, our fill per order). orders: (side, limit, MW)."""
    price, supply, demand = (np.asarray(a, float) for a in (price, supply, demand))
    base = clear(price, supply, demand)[0]
    if not orders:
        return base, base, np.zeros(0)
    for _, lim, _ in orders:
        price, supply, demand = _insert_level(price, supply, demand, float(lim))
    buy = sum(np.where(price <= lim, v, 0.0) for s, lim, v in orders if s == "buy")
    sell = sum(np.where(price >= lim, v, 0.0) for s, lim, v in orders if s == "sell")
    d, s = demand + buy, supply + sell
    p, q = clear(price, s, d)
    fills = np.zeros(len(orders))
    if not np.isfinite(p):
        return base, base, fills
    k = int(np.searchsorted(price, p))
    for side in ("buy", "sell"):
        idx = [i for i, o in enumerate(orders) if o[0] == side]
        if not idx:
            continue
        lims = np.array([orders[i][1] for i in idx])
        vols = np.array([orders[i][2] for i in idx])
        inside = lims > p if side == "buy" else lims < p
        fills[idx] = np.where(inside, vols, 0.0)
        marg = lims == p
        if marg.any():  # orders at the clearing price share the step pro rata with the others on it
            if side == "buy":
                beyond = d[k + 1] if k + 1 < len(price) else 0.0
                at_step = d[k] - beyond
            else:
                beyond = s[k - 1] if k > 0 else 0.0
                at_step = s[k] - beyond
            frac = np.clip((q - beyond) / at_step, 0.0, 1.0) if at_step > 0 else 0.0
            fills[np.array(idx)[marg]] = vols[marg] * frac
    return base, p, fills


def run(decide, prices, curves, tz, limit_mw, max_orders, start, floor=-500.0, cap=4000.0) -> pd.DataFrame:
    rows = []
    for day_str, day in prices.groupby("delivery_day", sort=True):
        if day["delivery_utc"].iloc[0] < start or day["realised"].isna().all():
            continue
        gate = day["gate_utc"].iloc[0]
        brief = bk.make_brief(day, tz, limit_mw, floor, cap, max_orders)
        err = ""
        try:
            orders = clip(decide(brief, bk.known_spreads(prices, gate)), brief["order_constraints"],
                          set(brief["products"]))
        except Exception as exc:  # live bot submits an empty book on failure
            err, orders = f"{type(exc).__name__}: {exc}", ()
        by_t = day.set_index("delivery_utc")
        book: dict = {}
        for o in orders:
            book.setdefault(pd.Timestamp(o.delivery_utc), []).append((o.side, o.price_eur_mwh, o.volume_mw))
        pnl = hrs = net_abs = 0.0
        for t, ob in book.items():
            r = by_t.loc[t]
            cv = curves.get(t)
            if cv is None or not np.isfinite(r["realised"]):
                continue
            base, p, fills = clear_book(*cv, ob)
            net = sum(f if s == "buy" else -f for (s, _, _), f in zip(ob, fills))
            da = r["da"] + (p - base)
            realised = r["realised"] - REALISED_K_IMBALANCE * net
            pnl += net * (realised - da)
            hrs += abs(net) > 1e-9
            net_abs += abs(net)
        rows.append({"day": day_str, "pnl": pnl, "traded_hours": hrs, "filled_mwh": net_abs,
                     "n_orders": len(orders), "error": err})
    return pd.DataFrame(rows)


def summarize(name: str, d: pd.DataFrame) -> dict:
    out = {"strategy": name}
    for n in (30, 90, 180, None):
        x = d if n is None else d.tail(n)
        k = "all" if n is None else f"{n}d"
        out[f"pnl_{k}"] = round(x["pnl"].sum())
        out[f"hrs_{k}"] = int(x["traded_hours"].sum())
    out["sharpe_d"] = round(d["pnl"].mean() / d["pnl"].std() * np.sqrt(365), 2) if d["pnl"].std() > 0 else 0.0
    out["errors"] = int((d["error"] != "").sum())
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--strategy", nargs="+", default=["bot.strategy:decide"])
    ap.add_argument("--limit-mw", type=float, default=20.0)
    ap.add_argument("--max-orders", type=int, default=1)
    ap.add_argument("--start", default="2023-07-01")
    ap.add_argument("--csv-dir", type=Path)
    a = ap.parse_args()
    archive = bk.newest_archive(bk.DEFAULT_HISTORY)
    tz = json.loads((archive / "manifest.json").read_text()).get("market_tz", "UTC")
    prices, curves = bk.load_prices(archive), load_curves(archive)
    res = []
    for spec in a.strategy:
        t0 = time.time()
        d = run(bk.load_decide(spec), prices, curves, tz, a.limit_mw, a.max_orders, pd.Timestamp(a.start, tz="UTC"))
        res.append(summarize(spec, d) | {"secs": round(time.time() - t0)})
        if a.csv_dir:
            d.to_csv(a.csv_dir / f"{spec.replace(':', '_')}_{a.limit_mw:g}_{a.max_orders}.csv", index=False)
    print(f"limit {a.limit_mw:g} MW, {a.max_orders} order(s)/side, from {a.start}, DA-curve + realised self-impact")
    print(pd.DataFrame(res).to_string(index=False))


if __name__ == "__main__":
    main()
