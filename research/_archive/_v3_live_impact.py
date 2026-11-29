"""Our live DA price impact, from released live curves already on disk (read-only, no API).

  uv run python research/_v3_live_impact.py

Live curves hold every team's orders, ours included. Per hour:
  * own impact: remove our accepted order (runs/live/pnl.jsonl: side, limit, MW) from the curve, re-clear,
    impact = adverse (DA_with_us − DA_without_us) / MW; also check that the re-clear reproduces the logged DA;
  * marginal slope at size v: on the curve without us, add a price-taker buy / sell of v MW (v = 20/60/180),
    slope = adverse move / v. Same statistic on the zero-team history for comparison.
Uncertainty: bootstrap over days (hours within a day share the curve regime).
Curve sources: runs/live/diag/curves_r0.json and research/scripts/live_impact/cache/curves_*.json (dumped by the
live-impact delegate).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from bot import backtest as bk  # noqa: E402
from bot.impact import clear  # noqa: E402

VOLS = (20.0, 60.0, 180.0)
OUT = ROOT / "runs" / "research" / "v3_impact"


def slopes(p, s, d, vols=VOLS) -> dict:
    base = clear(p, s, d)[0]
    out = {}
    for v in vols:
        out[f"buy{v:g}"] = (clear(p, s, d + v)[0] - base) / v
        out[f"sell{v:g}"] = (base - clear(p, s + v, d)[0]) / v
    return out


def load_live() -> dict[pd.Timestamp, tuple]:
    files = sorted((ROOT / "research/scripts/live_impact/cache").glob("curves_*.json"))
    files.append(ROOT / "runs/live/diag/curves_r0.json")
    out = {}
    for f in files:
        try:
            j = json.loads(f.read_text())
        except (OSError, ValueError):  # file being written by the dump loop
            continue
        for x in j.get("products", []):
            t = pd.Timestamp(x["delivery_start"]).tz_convert("UTC")
            out.setdefault(t, tuple(np.asarray(x[k], float) for k in
                                    ("price_eur_mwh", "cumulative_supply_mw", "cumulative_demand_mw")))
    return out


def our_orders() -> dict[pd.Timestamp, dict]:
    out = {}
    for line in (ROOT / "runs/live/pnl.jsonl").read_text().splitlines():
        r = json.loads(line)
        for h in r["hours"]:
            out[pd.Timestamp(f"{r['day']} {h['hour']}:00", tz="UTC")] = h
    return out


def remove_order(p, s, d, o):
    if o["side"] == "buy":
        return p, s, d - o["mw"] * (p <= o["price"])
    return p, s - o["mw"] * (p >= o["price"]), d


def boot_by_day(df: pd.DataFrame, col: str, rng, n=2000) -> tuple[float, float]:
    g = df.groupby(df.index.floor("D"))[col]
    sums, cnt = g.sum().to_numpy(), g.count().to_numpy()
    idx = rng.integers(0, len(sums), (n, len(sums)))
    m = sums[idx].sum(1) / cnt[idx].sum(1)
    return float(np.percentile(m, 5)), float(np.percentile(m, 95))


def main() -> None:
    rng = np.random.default_rng(0)
    live, ours = load_live(), our_orders()
    rows = []
    for t, (p, s, d) in sorted(live.items()):
        o = ours.get(t)
        r = {"t": t, "da_live": clear(p, s, d)[0]}
        if o is not None and o.get("filled") is not None:
            p0, s0, d0 = remove_order(p, s, d, o)
            da0 = clear(p0, s0, d0)[0]
            sgn = 1.0 if o["side"] == "buy" else -1.0
            r |= {"side": o["side"], "mw": o["mw"], "filled": o["filled"], "da_logged": o["da"], "da_ex_us": da0,
                  "own_move": sgn * (r["da_live"] - da0)}
            r["own_slope"] = r["own_move"] / o["mw"] if o["filled"] > 0 else np.nan
            p, s, d = p0, s0, d0
        r |= slopes(p, s, d)
        rows.append(r)
    L = pd.DataFrame(rows).set_index("t")
    L.to_csv(OUT / "live_da_slopes.csv")
    days = L.index.floor("D").nunique()
    print(f"live curves: {len(L)} h, {days} days ({L.index.min().date()}..{L.index.max().date()})")
    m = L.dropna(subset=["da_logged"])
    print(f"re-clear vs logged DA at our hours: max |diff| {np.abs(m.da_live - m.da_logged).max():.2e} ({len(m)} h)")
    f = m[m.filled > 0]
    print(f"OUR actual DA impact ({len(f)} filled h, avg {f.mw.mean():.1f} MW): mean move {f.own_move.mean():+.3f} "
          f"EUR/MWh, per MW {f.own_slope.mean():+.4f}, share of hours with move>0 {(f.own_move > 1e-9).mean():.2f}")

    H = __import__("bot._v1_backtest", fromlist=["load_curves"]).load_curves(bk.newest_archive(bk.DEFAULT_HISTORY))
    hs = pd.DataFrame({t: slopes(*c) for t, c in H.items()}).T
    daily = hs.groupby(hs.index.floor("D")).mean()
    res = []
    for col in [f"{sd}{v:g}" for v in VOLS for sd in ("buy", "sell")]:
        lo, hi = boot_by_day(L, col, rng)
        res.append({"k": col, "live_mean": L[col].mean(), "live_p50": L[col].median(), "live_boot90_lo": lo,
                    "live_boot90_hi": hi, "hist_mean": hs[col].mean(), "hist_jan": hs[hs.index.month == 1][col].mean(),
                    "hist_day_p05": daily[col].quantile(.05), "hist_day_p95": daily[col].quantile(.95)})
    R = pd.DataFrame(res).set_index("k")
    lo, hi = boot_by_day(L.assign(x=(L.buy60 + L.sell60) / 2), "x", rng)
    lo2, hi2 = boot_by_day(L.assign(x=(L.buy180 + L.sell180) / 2), "x", rng)
    print("\nmarginal price-taker DA slope on curves WITHOUT our order (EUR/MWh per MW):")
    print(R.round(4).to_string())
    print(f"both sides 60 MW: live {((L.buy60 + L.sell60) / 2).mean():.4f} [{lo:.4f}, {hi:.4f}]; "
          f"180 MW: live {((L.buy180 + L.sell180) / 2).mean():.4f} [{lo2:.4f}, {hi2:.4f}]  (90% day-bootstrap)")
    R.to_csv(OUT / "da_slope_summary.csv")


if __name__ == "__main__":
    main()
