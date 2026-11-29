"""Pre-deploy verification of the geometry solar forecast on the live decide path (v2rs -> v2rb -> v2r).

Checks, in order:
 1. import + warm() of the live strategy module, timed (must fit the round budget).
 2. v2r.predict(physical_solar=True) actually returns a finite solar_adjustment column
    (so the patch is live, not silently swallowed by v2rb's except -> v2rd fallback).
 3. v2rs.decide produces a full book on a spring day and on a winter day, with no exception,
    and the book is NOT identical to the v2rd fallback book (which would mean it fell back).
 4. magnitude of the adjustment and of the resulting order changes.

Read-only: no API calls, no order submission. Run with the project venv.
"""

from __future__ import annotations

import json
import sys
import time
import traceback
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from bot import backtest as bk  # noqa: E402
from bot import strategy_v2r as v2r  # noqa: E402
from bot import strategy_v2rd as v2rd  # noqa: E402
from bot import strategy_v2rs as v2rs  # noqa: E402

DAYS = ["2024-04-15", "2024-06-12", "2024-01-17"]  # two spring/solar days, one winter control


def main() -> None:
    fails: list[str] = []

    print("=== 1. warm() on the live path (v2rs.warm -> v2rb.warm -> solar_geometry.fitted) ===")
    t0 = time.monotonic()
    try:
        v2rs.warm()
        warm_s = time.monotonic() - t0
        print(f"warm ok: {warm_s:.1f}s")
        if warm_s > 25:
            fails.append(f"warm() took {warm_s:.1f}s, too slow for a 60s round with a 20s round coming at 04:00")
    except Exception:
        traceback.print_exc()
        fails.append("warm() raised")
        print("\nRESULT: FAIL (warm)")
        sys.exit(1)

    archive = bk.newest_archive(bk.DEFAULT_HISTORY)
    tz = json.loads((archive / "manifest.json").read_text()).get("market_tz", "UTC")
    prices = bk.load_prices(archive)

    for day_str in DAYS:
        print(f"\n=== day {day_str} ===")
        day = prices[prices["delivery_day"] == day_str]
        if day.empty:
            print("  not in history, skipped")
            continue
        brief = bk.make_brief(day, tz, 20.0, -500.0, 4000.0, 10)
        spreads = bk.known_spreads(prices, day["gate_utc"].iloc[0])

        # 2. the adjustment is really computed
        pred_plain = v2r.predict(brief, spreads)
        pred_solar = v2r.predict(brief, spreads, physical_solar=True)
        if pred_solar is None or "solar_adjustment" not in pred_solar:
            fails.append(f"{day_str}: predict(physical_solar=True) gave no solar_adjustment")
            continue
        adj = pred_solar["solar_adjustment"].to_numpy(float)
        if not np.isfinite(adj).all():
            fails.append(f"{day_str}: solar_adjustment has non-finite values")
        hours = pred_solar["delivery_utc"].dt.hour.to_numpy()
        mid = (hours >= 9) & (hours <= 15)
        print(f"  solar_adjustment EUR/MWh: mean {adj.mean():+.2f}  min {adj.min():+.2f}  max {adj.max():+.2f}")
        print(f"    09-15 UTC mean {adj[mid].mean():+.2f}   other hours mean {adj[~mid].mean():+.2f}")
        if np.abs(adj).max() > 60:
            fails.append(f"{day_str}: |solar_adjustment| up to {np.abs(adj).max():.1f} EUR/MWh, implausible")
        s_plain = pred_plain["s_hat"].to_numpy(float)
        print(f"  Shat without solar: mean {s_plain.mean():+.2f}; shifted mean {(s_plain + adj).mean():+.2f}")

        # 3. the live book
        book_live = v2rs.decide(brief, spreads)
        book_v2rd = v2rd.decide(brief, spreads)
        n_side = {}
        for o in book_live:
            n_side[o["side"]] = n_side.get(o["side"], 0) + 1
        mw = sum(o["volume_mw"] * (1 if o["side"] == "buy" else -1) for o in book_live)
        print(f"  v2rs book: {len(book_live)} orders {n_side}, net {mw:+.1f} MW")
        if not book_live:
            fails.append(f"{day_str}: v2rs returned an EMPTY book")
        if book_live == book_v2rd:
            fails.append(f"{day_str}: v2rs book identical to the v2rd fallback -> patch fell back silently")
        flips = int(np.sum(np.sign(s_plain) != np.sign(s_plain + adj)))
        print(f"  hours where the solar term flips the side: {flips}/{len(adj)}")

    print("\n" + "=" * 60)
    if fails:
        print("RESULT: FAIL")
        for f in fails:
            print("  -", f)
        sys.exit(1)
    print("RESULT: PASS - live path imports, warms, computes the solar term and books a full day.")


if __name__ == "__main__":
    main()
