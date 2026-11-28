"""Exact-input counterfactual of the fuel-trailing limits on the live 60 MW days (07-31..08-28).

fuel_anchor.json (VM copy) records every tranche whose limit the fuel anchor moved: [hour, side, mw, base, fuel].
bot.jsonl gives the sides the anchor was actually active on. Live book = fuel limit on active sides, base elsewhere.
No-fuel book = base everywhere. Fill rule: fixed live DA (bot.backtest.settle), i.e. no re-clear; the check below
reports how well that rule reproduces the live fills of the active tranches.

  uv run python -I research/live60_diag/fuel_cf.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))
from bot.backtest import settle  # noqa: E402
import diag  # noqa: E402


def main() -> None:
    fa = json.loads((HERE / "data/vm/fuel_anchor.json").read_text())["days"]
    sides = {}
    for line in (HERE / "data/vm/bot.jsonl").read_text().splitlines():
        r = json.loads(line)
        if r.get("day") and "fuel_anchor" in r:
            sides[r["day"]] = set(r["fuel_anchor"].get("sides") or [])
    by = diag.rounds(HERE / "data/vm/pnl.jsonl")
    out, chk = [], [0, 0]
    for day, recs in sorted(fa.items()):
        if day not in by:
            continue
        hrs = {}
        for h in by[day]["hours"]:
            hrs.setdefault(int(h["hour"]), (h["da"], h["realised"]))
        act = sides.get(day, set())
        delta = 0.0
        for hour, side, mw, base, fuel in recs:
            if side not in act or hour not in hrs or hrs[hour][0] is None:
                continue
            da, rp = hrs[hour]
            _, p_live = settle(side, fuel, mw, da, rp)
            _, p_base = settle(side, base, mw, da, rp)
            delta += p_live - p_base
            live = [h for h in by[day]["hours"] if int(h["hour"]) == hour and h["side"] == side and abs(h["price"] - fuel) < 1e-6]
            if live:
                chk[0] += 1
                chk[1] += int((float(live[0]["filled"] or 0) > 0) == ((fuel >= da) if side == "buy" else (fuel <= da)))
        out.append((day, sorted(act), delta))
    x = np.array([d for _, _, d in out])
    for day, act, d in out:
        print(f"{day} active={','.join(act) or '-':8s} fuel − base {d:+10.0f}")
    print(f"\nfuel-trailing on live 60 MW days: Σ {x.sum():+,.0f}  mean {x.mean():+,.0f}/d  t {diag.tstat(x):.2f}  "
          f"boot95 {tuple(round(v) for v in diag.boot(x))}  days {len(x)} (active {sum(1 for _, a, _ in out if a)})")
    print(f"fill-rule check on active tranches: {chk[1]}/{chk[0]} live fills reproduced")


if __name__ == "__main__":
    main()
