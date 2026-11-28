"""Live FUEL_LIMITS check: shadow edge by side and day, actual applied contribution, and per-round latency.

Inputs are read-only copies of the VM's runs/live/{bot.jsonl,pnl.jsonl,fuel_anchor.json}:
  scp sf-vm:/srv/hackathon/apps/second-foundation-quant/runs/live/{bot.jsonl,pnl.jsonl,fuel_anchor.json} DIR/
  python3 research/fuel_limits_check/live.py DIR
Settlement is the bot's own shadow rule (bot/backtest.settle: fill iff DA crosses the limit, PnL = MW·(realised − DA)),
i.e. no own-impact; at 60/180 MW the real effect of extra fills is worse (crowd/impact), so this is an upper bound.
"""
from __future__ import annotations

import json
import statistics as st
import sys
from collections import defaultdict
from pathlib import Path


def settle(side, price, mw, da, realised):
    filled = (side == "buy" and da <= price) or (side == "sell" and da >= price)
    return (mw if side == "buy" else -mw) * (realised - da) if filled else 0.0


def tstat(x):
    return st.mean(x) / st.stdev(x) * len(x) ** 0.5 if len(x) > 2 and st.stdev(x) > 0 else float("nan")


def main(src: Path):
    bot = [json.loads(x) for x in (src / "bot.jsonl").read_text().splitlines()]
    pnl = {}
    for x in (src / "pnl.jsonl").read_text().splitlines():
        r = json.loads(x)
        if not r.get("voided_by"):
            pnl[r["day"]] = {int(h["hour"]): h for h in r["hours"]}
    state = json.loads((src / "fuel_anchor.json").read_text())["days"]
    # Sides actually switched to fuel limits on each day = the accepted (last logged) round for that day.
    used = {}
    for r in bot:
        if r.get("fuel_anchor") and r.get("day"):
            used[r["day"]] = set(r["fuel_anchor"].get("sides", []))

    print("== Shadow edge per settled day (fuel − base limits, impact-free), from fuel_anchor.json ==")
    print("day        buy_edge  sell_edge  n_changed  applied_sides  applied_EUR")
    per = defaultdict(list)
    applied_total = []
    for day in sorted(state):
        if day not in pnl:
            continue
        edge = {"buy": 0.0, "sell": 0.0}
        for hour, side, mw, old, new in state[day]:
            h = pnl[day].get(hour)
            if h is None or h.get("realised") is None:
                continue
            edge[side] += settle(side, new, mw, h["da"], h["realised"]) - settle(side, old, mw, h["da"], h["realised"])
        sides = used.get(day, set())
        applied = sum(edge[s] for s in sides)
        applied_total.append(applied)
        for s in edge:
            per[s].append(edge[s])
        per["both"].append(edge["buy"] + edge["sell"])
        print(f"{day}  {edge['buy']:9.0f}  {edge['sell']:9.0f}  {len(state[day]):9d}  {','.join(sorted(sides)) or '-':13s}  {applied:10.0f}")
    for k, v in per.items():
        print(f"{k:5s}: n={len(v)} mean {st.mean(v):.0f} €/d  t {tstat(v):.2f}  +{sum(x > 0 for x in v)}/−{sum(x < 0 for x in v)} days")
    print(f"applied (rule as run): n={len(applied_total)} mean {st.mean(applied_total):.0f} €/d  "
          f"sum {sum(applied_total):.0f}  t {tstat(applied_total):.2f}")

    print("\n== Trailing shadow_edge as logged (mean €/settled day over ≤28 d window), by round ==")
    modes = defaultdict(int)
    for r in bot:
        fa = r.get("fuel_anchor")
        if fa:
            modes[fa["mode"]] += 1
    print("rounds by mode:", dict(modes))
    active_days = sorted(d for d, s in used.items() if s)
    print(f"days with ≥1 fuel side applied: {len(active_days)} of {len(used)}: {active_days[0]}..{active_days[-1]}" if active_days else "none")

    print("\n== Latency by live segment (late-start rounds with left_s < 50 excluded) ==")

    def seg(r):
        s = r.get("strategy") or ""
        if not s or s.startswith("v2rb") or "no_dhat" in s:
            return None
        return {"v2rs": "1 v2rs", "v2rs-fuel-trailing": "2 +fuel", "v2rs-fuel-trailing-kguard-nosolar": "3 +kguard-nosolar"}.get(
            s, "4 +wind-level" if s.endswith("wind-level") else "5 +thermal-nuc")

    g = defaultdict(list)
    for r in bot:
        k = seg(r)
        if k and r.get("decide_s") is not None and (r.get("left_s") or 0) >= 50:
            g[k].append(r)
    print("segment            n  decide_s med/p90/max   feeds_s med  decide−feeds med/max   left_s min  submit_s max")
    for k in sorted(g):
        v = g[k]
        d = sorted(r["decide_s"] for r in v)
        o = sorted(r["decide_s"] - (r.get("feeds_s") or 0) for r in v)
        print(f"{k:18s} {len(v):2d}  {st.median(d):.2f}/{d[int(.9 * len(d))]:.2f}/{d[-1]:.2f}"
              f"          {st.median(r.get('feeds_s') or 0 for r in v):.2f}        {st.median(o):.2f}/{o[-1]:.2f}"
              f"            {min(r['left_s'] for r in v):.1f}       {max(r['submit_s'] for r in v):.2f}")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
