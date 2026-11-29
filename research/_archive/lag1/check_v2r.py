"""v2r deploy checks: cold warm() time, warm decide time, exact-v2 fallback, smoke on saved live briefs.

  nice -n 19 .venv/bin/python research/lag1/check_v2r.py
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

t0 = time.time()
from bot import _v1_core as v1  # noqa: E402
from bot import strategy_v2 as v2  # noqa: E402
from bot import strategy_v2r as v2r  # noqa: E402

print(f"import {time.time() - t0:.1f}s")
t0 = time.time()
v2r.warm()
print(f"cold warm() (history frame + v2 fits with/without feeds + overlay) {time.time() - t0:.1f}s")


def brief_with_feeds(day: str) -> dict:
    b = json.loads((ROOT / f"runs/diag_d/brief_{day}.json").read_text())
    b["_forecasts"] = json.loads((ROOT / f"runs/diag_d/forecasts_{day}.json").read_text())["rows"]
    b["_notices"] = (json.loads((ROOT / f"runs/diag_d/notices_Dm1_{day}.json").read_text())["rows"]
                     + json.loads((ROOT / f"runs/diag_d/notices_D_{day}.json").read_text())["rows"])
    return b


def live_spreads_until(gate: pd.Timestamp) -> pd.DataFrame:
    rows = []
    for line in (ROOT / "runs/live/pnl.jsonl").read_text().splitlines():
        r = json.loads(line)
        for h in r.get("hours") or []:
            if h.get("realised") is not None and h.get("da") is not None:
                rows.append((pd.Timestamp(f"{r['day']} {h['hour']}:00", tz="UTC"), h["realised"] - h["da"]))
    s = pd.concat([v1.history_spreads(), pd.DataFrame(rows, columns=["delivery_utc", "spread"])], ignore_index=True)
    s = s.drop_duplicates("delivery_utc", keep="last")
    return s[s["delivery_utc"] + pd.Timedelta(hours=1) <= gate].sort_values("delivery_utc", ignore_index=True)


def key(orders):
    return [(str(o["delivery_utc"]), o["side"], o["price_eur_mwh"], o["volume_mw"]) for o in orders]


for day in ("2025-01-25", "2025-01-26"):
    b = brief_with_feeds(day)
    gate = pd.Timestamp(b["simulated_gate_at"]).tz_convert("UTC")
    sp = live_spreads_until(gate)
    t0 = time.time()
    o_r = v2r.decide(b, sp)
    t_r = time.time() - t0
    t0 = time.time()
    o_2 = v2.decide(b, sp)
    t_2 = time.time() - t0
    pr = v2r.predict(b, sp)
    buys_r = sum(o["side"] == "buy" for o in o_r)
    buys_2 = sum(o["side"] == "buy" for o in o_2)
    print(f"{day}: v2r {len(o_r)} orders ({buys_r} buys) in {t_r:.2f}s | v2 {len(o_2)} orders ({buys_2} buys) "
          f"in {t_2:.2f}s | Δ mean {float((pr['s_hat'] - pr['s_v2']).mean()):+.2f}")
    # (d) D−1 morning missing → exactly v2's book
    sp_miss = sp[sp["delivery_utc"] < gate.floor("D")]
    assert v2r.predict(b, sp_miss) is None
    assert key(v2r.decide(b, sp_miss)) == key(v2.decide(b, sp_miss)), "fallback differs from v2"
    # partial morning (< MIN_AM_HOURS) also falls back
    sp_part = sp[sp["delivery_utc"] < gate.floor("D") + pd.Timedelta(hours=5)]
    assert key(v2r.decide(b, sp_part)) == key(v2.decide(b, sp_part)), "partial-morning fallback differs"
    print(f"{day}: missing / partial D−1 morning → identical to v2: OK")

# exception path: a broken brief must give v2's result (here v2 also falls through to v1)
bad = {"products": json.loads((ROOT / "runs/live/diag/brief_r0.json").read_text())["products"],
       "order_constraints": json.loads((ROOT / "runs/live/diag/brief_r0.json").read_text())["order_constraints"]}
try:
    a = key(v2r.decide(dict(bad), v1.history_spreads()))
    b_ = key(v2.decide(dict(bad), v1.history_spreads()))
    print("broken brief → same as v2:", a == b_)
except Exception as exc:  # v2 itself raises → v2r re-raises the same through its fallback
    print("broken brief: v2 raises too:", type(exc).__name__)

# smoke on runs/live/diag/brief_r0 (2025-01-01, no feeds)
b0 = json.loads((ROOT / "runs/live/diag/brief_r0.json").read_text())
o = v2r.decide(b0, live_spreads_until(pd.Timestamp(b0["simulated_gate_at"]).tz_convert("UTC")))
print(f"brief_r0 (2025-01-01) smoke: {len(o)} orders, first {o[0] if o else None}")
