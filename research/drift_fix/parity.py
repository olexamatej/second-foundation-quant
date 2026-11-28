"""Parity + timing: strategy_v2rb with K=0 must equal strategy_v2rd.decide exactly; time warm() and warm decide.

Cases: runs/live/diag/brief_r0.json (history spreads), runs/diag_d/brief_* with feeds, 5 history days (bk briefs,
spreads with `da`), and live days 02-08..02-12 (released outlook, history+live spreads with `da`; v2rd's D̂ cache
seeded from research/drift_fix/shat_v2r_live.parquet so its bias path is exercised).

  nice -n 19 .venv/bin/python research/drift_fix/parity.py
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).parent))

from bot import _v1_core as v1  # noqa: E402
from bot import backtest as bk  # noqa: E402
from bot import strategy_v2rd as v2rd  # noqa: E402
from bot import strategy_v2rb as v2rb  # noqa: E402


def cases():
    archive = bk.newest_archive(bk.DEFAULT_HISTORY)
    prices = bk.load_prices(archive)
    hs = prices[["delivery_utc", "spread", "da"]].dropna().reset_index(drop=True)
    yield "brief_r0", json.loads((ROOT / "runs/live/diag/brief_r0.json").read_text()), hs
    for f in sorted((ROOT / "runs/diag_d").glob("brief_*.json")):
        d = f.stem.split("_")[1]
        b = json.loads(f.read_text())
        b["_forecasts"] = json.loads((ROOT / f"runs/diag_d/forecasts_{d}.json").read_text())["rows"]
        b["_notices"] = (json.loads((ROOT / f"runs/diag_d/notices_Dm1_{d}.json").read_text())["rows"]
                         + json.loads((ROOT / f"runs/diag_d/notices_D_{d}.json").read_text())["rows"])
        yield f"diag_d {d}", b, hs  # D−1 morning missing from history -> both fall back to v2
    for d in ("2024-03-05", "2024-06-18", "2024-09-10", "2024-11-20", "2024-12-15"):
        day = prices[prices["delivery_day"] == d]
        b = bk.make_brief(day, "UTC", 20.0, -500.0, 4000.0, 1)
        g = day["gate_utc"].iloc[0]
        yield f"hist {d}", b, prices[(prices["end_utc"] <= g) & prices["spread"].notna()][["delivery_utc", "spread", "da"]]
    import live_replay as lr
    rounds = lr.live_rounds()
    lh = pd.read_csv(lr.LIVE)
    lh["t"] = pd.to_datetime(lh["delivery_start"], utc=True)
    sp = lr.all_spreads(rounds, lh)
    da = pd.concat([prices[["delivery_utc", "da"]].dropna(),
                    pd.DataFrame([(pd.Timestamp(f"{d} {h['hour']}:00", tz="UTC"), h["da"]) for d, r in rounds.items()
                                  for h in r["hours"] if h.get("da") is not None], columns=["delivery_utc", "da"])])
    sp = sp.merge(da.drop_duplicates("delivery_utc", keep="last"), on="delivery_utc", how="left")
    seed = pd.read_parquet(ROOT / "research/drift_fix/shat_v2r_live.parquet")
    v2rd._DHAT.update(zip(pd.to_datetime(seed["delivery_utc"], utc=True), seed["d_hat"]))
    lr.OUTLOOK = lr.outlooks()
    for d in ("2025-02-08", "2025-02-09", "2025-02-10", "2025-02-11", "2025-02-12"):
        day = pd.Timestamp(d, tz="UTC")
        ts = [t for t in lr.OUTLOOK if t.startswith(d)]
        b = {"products": ts, "outlook": [lr.OUTLOOK[t] for t in ts], "simulated_gate_at": str(day - pd.Timedelta(hours=12)),
             "order_constraints": {"price_floor_eur_mwh": -500.0, "price_cap_eur_mwh": 4000.0, "max_buy_mw_per_product": 20.0,
                                   "max_sell_mw_per_product": 20.0, "max_orders_per_side_per_product": 1}}
        yield f"live {d}", b, lr.gate_spreads(sp, day)


def main() -> None:
    t = time.time()
    v2rb.warm()
    print(f"warm {time.time() - t:.1f}s")
    ok = True
    for name, b, sp in cases():
        ref = v2rd.decide(b, sp)
        v2rb.K = 0.0
        got0 = v2rb.decide(b, sp)
        v2rb.K = 0.5
        t = time.time()
        got5 = v2rb.decide(b, sp)
        dt = time.time() - t
        p = v2rb.v2r.predict(b, sp)
        sh = None if p is None else v2rb.drift_shift(b, sp, p)
        same = got0 == ref
        ok &= same
        print(f"{name:16s} k=0 identical={same} n={len(ref)}  k=0.5 decide {dt:.2f}s  "
              f"shift={sh if sh is None else round(sh, 2)} bias={v2rd.bias(sp, v2rb.v2._gate(b), v2rd._DHAT)[0]:.1f} changed={got5 != ref}")
    # fallback on exception: corrupt store -> must return exact v2r
    orig = v2rb.core_b.shift
    v2rb.core_b.shift = lambda *a, **k: 1 / 0
    ok &= v2rb.decide(b, sp) == v2rd.decide(b, sp)
    v2rb.core_b.shift = orig
    print("exception fallback ok", ok)
    print("PARITY", "OK" if ok else "FAIL")


if __name__ == "__main__":
    main()
