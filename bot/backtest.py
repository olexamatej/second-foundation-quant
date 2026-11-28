"""Walk-forward backtest of any `decide(brief, spreads)` on the local zero-team history. No API calls.

  uv run python bot/backtest.py                         # bot.strategy:decide, 180 MW limit
  uv run python bot/backtest.py --limit-mw 20 60 180    # one report per limit
  uv run python bot/backtest.py --strategy mymod:decide --selfcheck

For each delivery day D the strategy sees a brief-like dict (24 hourly UTC products of D, market_timezone,
order_constraints) and only the spreads whose hourly product ended by D's gate (12:00 UTC on D-1).
Orders pass through bot/run.py's `clip`, the same as live. Fill at the zero-team DA price: buy fills when
DA <= limit, sell when DA >= limit. PnL = ±MW × (realised − DA).

CAVEAT: no price impact. Our orders would move the auction (DA) and, possibly, the settlement price; the
historical DA is the zero-team clearing price. Large volumes (60/180 MW) are optimistic here.
"""

from __future__ import annotations

import argparse
import importlib
import json
import sys
from datetime import date
from pathlib import Path
from typing import Any, Callable

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "kit"))
sys.path.insert(0, str(ROOT))

from bot.run import clip  # noqa: E402

DEFAULT_HISTORY = ROOT / "data" / "history"
WINDOWS = (30, 90, 180)


# ---------- data ----------

def newest_archive(root: Path) -> Path:
    dirs = {f.parent for f in root.glob("*/manifest.json")}
    if not dirs:
        raise SystemExit(f"no history archive under {root}")
    return max(dirs, key=lambda p: p.stat().st_mtime)


def load_prices(archive: Path) -> pd.DataFrame:
    df = pd.concat([pd.read_parquet(f) for f in sorted(archive.glob("prices_hourly/*.parquet"))])
    out = pd.DataFrame({
        "delivery_utc": pd.to_datetime(df["delivery_utc"], utc=True),
        "delivery_day": df["delivery_day"].astype(str),
        "gate_utc": pd.to_datetime(df["gate_utc"], utc=True),
        "da": df["day_ahead_price_eur_mwh"].astype(float),
        "realised": df["realised_price_eur_mwh"].astype(float),
    })
    out = out.drop_duplicates("delivery_utc", keep="last").sort_values("delivery_utc", ignore_index=True)
    out["spread"] = out["realised"] - out["da"]
    out["end_utc"] = out["delivery_utc"] + pd.Timedelta(hours=1)
    return out


# ---------- pure pieces ----------

def utc(ts: pd.Timestamp):
    """Aware UTC datetime, as the client decodes brief timestamps."""
    return ts.tz_convert("UTC").to_pydatetime()


def make_brief(day: pd.DataFrame, tz: str, limit_mw: float, floor: float, cap: float,
               max_orders: int) -> dict[str, Any]:
    return {
        "delivery_day": date.fromisoformat(day["delivery_day"].iloc[0]),
        "simulated_gate_at": utc(day["gate_utc"].iloc[0]),
        "market_timezone": tz,
        "products": [utc(t) for t in day["delivery_utc"]],
        "product_ends": [utc(t) for t in day["end_utc"]],
        "order_constraints": {
            "price_floor_eur_mwh": floor,
            "price_cap_eur_mwh": cap,
            "max_buy_mw_per_product": limit_mw,
            "max_sell_mw_per_product": limit_mw,
            "max_orders_per_side_per_product": max_orders,
        },
    }


def known_spreads(prices: pd.DataFrame, gate: pd.Timestamp) -> pd.DataFrame:
    """Spreads of hourly products that had ended by the gate (released at product end)."""
    k = prices[(prices["end_utc"] <= gate) & prices["spread"].notna()]
    return k[["delivery_utc", "spread"]].reset_index(drop=True)


def settle(side: str, price: float, volume_mw: float, da: float, realised: float) -> tuple[float, float]:
    """(filled signed MW, PnL EUR) of one hourly order at the given DA and realised prices."""
    if not (np.isfinite(da) and np.isfinite(realised)):
        return 0.0, 0.0
    filled = (side == "buy" and da <= price) or (side == "sell" and da >= price)
    if not filled:
        return 0.0, 0.0
    mw = volume_mw if side == "buy" else -volume_mw
    return mw, mw * (realised - da)


def selfcheck() -> None:
    assert settle("buy", 80.0, 10.0, 80.0, 75.0) == (10.0, -50.0)   # docs example
    assert settle("sell", 80.0, 10.0, 80.0, 75.0) == (-10.0, 50.0)  # docs example, sold
    assert settle("buy", 79.0, 10.0, 80.0, 75.0) == (0.0, 0.0)      # DA above buy limit: no fill
    assert settle("sell", 81.0, 10.0, 80.0, 75.0) == (0.0, 0.0)     # DA below sell limit: no fill
    assert settle("buy", 80.0, 10.0, 80.0, float("nan")) == (0.0, 0.0)
    print("selfcheck ok: buy 10 MW @80, DA 80, settle 75 -> -50 EUR")


# ---------- engine ----------

def run(decide: Callable, prices: pd.DataFrame, tz: str, limit_mw: float, floor: float, cap: float,
        max_orders: int, min_history_days: int = 0) -> pd.DataFrame:
    """One row per settled delivery day: pnl, n_orders, filled_mwh, gross_mwh, error."""
    start = prices["delivery_utc"].min() + pd.Timedelta(days=min_history_days)
    rows = []
    for day_str, day in prices.groupby("delivery_day", sort=True):
        if day["delivery_utc"].iloc[0] < start or day["realised"].isna().all():
            continue
        gate = day["gate_utc"].iloc[0]
        brief = make_brief(day, tz, limit_mw, floor, cap, max_orders)
        row = {"day": day_str, "pnl": 0.0, "n_orders": 0, "net_mwh": 0.0, "gross_mwh": 0.0, "error": ""}
        try:
            orders = clip(decide(brief, known_spreads(prices, gate)), brief["order_constraints"],
                          set(brief["products"]))
        except Exception as exc:  # live bot submits an empty book on failure
            row["error"] = f"{type(exc).__name__}: {exc}"
            orders = ()
        by_t = day.set_index("delivery_utc")
        for o in orders:
            r = by_t.loc[pd.Timestamp(o.delivery_utc)]
            mw, pnl = settle(o.side, o.price_eur_mwh, o.volume_mw, r["da"], r["realised"])
            row["pnl"] += pnl
            row["net_mwh"] += mw
            row["gross_mwh"] += abs(mw)
        row["n_orders"] = len(orders)
        rows.append(row)
    return pd.DataFrame(rows)


def summarize(days: pd.DataFrame) -> dict[str, Any]:
    p = days["pnl"]
    traded = days[days["gross_mwh"] > 0]
    sd = p.std(ddof=1)
    return {
        "days": len(days),
        "traded_days": len(traded),
        "total_pnl": round(p.sum(), 0),
        "pnl_per_day": round(p.mean(), 1),
        "sharpe_daily": round(p.mean() / sd, 3) if sd > 0 else float("nan"),
        "sharpe_ann": round(p.mean() / sd * np.sqrt(365), 2) if sd > 0 else float("nan"),
        "hit_rate": round((traded["pnl"] > 0).mean(), 3) if len(traded) else float("nan"),
        "eur_per_mwh": round(p.sum() / days["gross_mwh"].sum(), 2) if days["gross_mwh"].sum() else float("nan"),
        "errors": int((days["error"] != "").sum()),
        "worst5": [(d, round(v, 0)) for d, v in days.nsmallest(5, "pnl")[["day", "pnl"]].itertuples(index=False)],
    }


def report(days: pd.DataFrame, limit_mw: float) -> None:
    print(f"\n=== limit {limit_mw:g} MW/product/side  (no price impact!) ===")
    for label, sub in [(f"last {w}d", days.tail(w)) for w in WINDOWS] + [("all", days)]:
        s = summarize(sub)
        print(f"{label:>9}: total {s['total_pnl']:>12,.0f}  /day {s['pnl_per_day']:>10,.1f}  "
              f"Sharpe {s['sharpe_daily']:+.3f} (ann {s['sharpe_ann']:+.2f})  hit {s['hit_rate']:.3f}  "
              f"EUR/MWh {s['eur_per_mwh']:+.2f}  traded {s['traded_days']}/{s['days']}  err {s['errors']}")
        print(f"{'':>9}  worst5: " + ", ".join(f"{d} {v:,.0f}" for d, v in s["worst5"]))


def load_decide(spec: str) -> Callable:
    mod, _, fn = spec.partition(":")
    return getattr(importlib.import_module(mod), fn or "decide")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--strategy", default="bot.strategy:decide", help="module:function")
    ap.add_argument("--history", type=Path, default=DEFAULT_HISTORY)
    ap.add_argument("--limit-mw", type=float, nargs="+", default=[180.0])
    ap.add_argument("--floor", type=float, default=-500.0, help="price_floor_eur_mwh (live: read the brief)")
    ap.add_argument("--cap", type=float, default=4000.0, help="price_cap_eur_mwh (live: read the brief)")
    ap.add_argument("--max-orders", type=int, default=10, help="max_orders_per_side_per_product")
    ap.add_argument("--min-history-days", type=int, default=0, help="skip the first N days (warm-up)")
    ap.add_argument("--csv", type=Path, help="write per-day results (last limit) here")
    ap.add_argument("--selfcheck", action="store_true")
    args = ap.parse_args()

    selfcheck()
    if args.selfcheck:
        return
    archive = newest_archive(args.history)
    tz = json.loads((archive / "manifest.json").read_text()).get("market_tz", "UTC")
    prices = load_prices(archive)
    print(f"history {archive.name[:12]}: {prices['delivery_day'].nunique()} days, "
          f"{prices['delivery_utc'].min():%Y-%m-%d}..{prices['delivery_utc'].max():%Y-%m-%d}, tz {tz}; "
          f"strategy {args.strategy}")
    decide = load_decide(args.strategy)
    for lim in args.limit_mw:
        days = run(decide, prices, tz, lim, args.floor, args.cap, args.max_orders, args.min_history_days)
        report(days, lim)
        if args.csv:
            days.to_csv(args.csv, index=False)


if __name__ == "__main__":
    main()
