"""Offline rehearsal of the 00:00 and 04:00 CET phase transitions: the REAL bot loop (bot/run.py or bot/run_next.py
main()) against runs/rehearsal/fake_api.py through the real kit GameClient. No network, no key, live files untouched
(the bot's log goes to runs/rehearsal/logs/).

  .venv/bin/python runs/rehearsal/rehearse.py --runner run --scenario t00 [--prep 4.2] [--neighbours]

Scenarios (one fresh process each = cold start, like a sf-bot restart right before the phase):
  t00      1 × 60 s/20 MW/1 order, then 3 × 30 s/60 MW/10 orders   (00:00 CET)
  t04      1 × 30 s/60 MW/10,      then 4 × 20 s/180 MW/10          (04:00 CET)
  cold20   4 × 20 s/180 MW/10, bot (re)started into the first 20 s round (refit inside a 20 s round)
Output: runs/rehearsal/results/<runner>_<scenario>[_nb].json and a printed summary.
"""

from __future__ import annotations

import argparse
import importlib
import importlib.util
import json
import os
import sys
import threading
import time
from collections import Counter
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "kit"))
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

os.environ["SF_HACKATHON_API_URL"] = "http://fake.invalid"  # never the real API
os.environ["SF_HACKATHON_API_KEY"] = "offline-rehearsal"

from sf_hackathon_client import GameClient as RealGameClient  # noqa: E402

from fake_api import FakeGame, History, Phase, neighbours  # noqa: E402

SCEN = {
    "t00": [Phase(60, 20, 1, 1), Phase(30, 60, 10, 3)],
    "t04": [Phase(30, 60, 10, 1), Phase(20, 180, 10, 4)],
    "cold20": [Phase(20, 180, 10, 4)],
}


def window_max(ts: list[float], w: float = 1.0) -> int:
    ts, best, j = sorted(ts), 0, 0
    for i, t in enumerate(ts):
        while ts[j] < t - w:
            j += 1
        best = max(best, i - j + 1)
    return best


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runner", default="run", help="bot.<name>, or patched/<name> from runs/rehearsal/patched")
    ap.add_argument("--scenario", choices=list(SCEN), default="t00")
    ap.add_argument("--prep", type=float, default=4.2)
    ap.add_argument("--neighbours", action="store_true", help="other processes on the same key (pnl_watch, fetch)")
    ap.add_argument("--late", type=float, default=0.0, help="bot (re)starts this many seconds into round 1")
    ap.add_argument("--first-day", default="2024-01-21")
    a = ap.parse_args()
    phases = SCEN[a.scenario]
    name = f"{a.runner.replace('/', '_')}_{a.scenario}" + ("_nb" if a.neighbours else "") + (f"_prep{a.prep:g}" if a.prep != 4.2 else "") + (f"_late{a.late:g}" if a.late else "")
    out_dir = Path(__file__).resolve().parent
    (out_dir / "logs").mkdir(exist_ok=True)
    (out_dir / "results").mkdir(exist_ok=True)

    hist = History(a.first_day, sum(p.n_rounds for p in phases))
    t_import = time.monotonic()
    if a.runner.startswith("patched/"):
        spec = importlib.util.spec_from_file_location(a.runner[8:], out_dir / f"{a.runner}.py")
        run = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(run)
        run.ROOT = ROOT  # the copy lives two levels deeper than bot/
    else:
        run = importlib.import_module(f"bot.{a.runner}")
    t_import = time.monotonic() - t_import
    t_import = round(t_import, 2)
    run.LOG = out_dir / "logs" / f"{name}.jsonl"
    run.LOG.unlink(missing_ok=True)
    assert "fake.invalid" in run.URL

    game = FakeGame(phases, hist, prep_s=a.prep, start_in_s=-a.late)

    def factory(who: str = "bot"):
        def make(*args, **kw):
            c = RealGameClient(*args, transport=httpx.MockTransport(game), **kw)
            c._client.headers["X-Who"] = who
            return c
        return make

    run.GameClient = factory("bot")
    stop = threading.Event()
    if a.neighbours:
        neighbours(lambda who: factory(who)("http://fake.invalid", "x", timeout=5.0, max_retries=1,
                                            max_retry_delay=1.0), stop)
    sys.argv = [f"bot/{a.runner}.py"]
    t0 = time.monotonic()
    run.main()
    stop.set()
    wall = time.monotonic() - t0

    rows = [json.loads(line) for line in run.LOG.read_text().splitlines()] if run.LOG.exists() else []
    bot_reqs = [e for e in game.log if e["who"] == "bot"]
    report = {"name": name, "load_avg": os.getloadavg(), "wall_s": round(wall, 1), "import_s": round(t_import, 2),
              "rounds": [], "rate": {}, "rows": rows}
    for r in game.rounds:
        rr = [row for row in rows if row["round"] == r["id"]]
        puts = [b for b in game.books if b["round"] == r["number"]]
        ok = [b for b in puts if b["status"] == 200]
        ph = r["phase"]
        last = ok[-1] if ok else {}
        reqs = [e for e in bot_reqs if r["starts_at"] <= e["utc"] < r["deadline"]]
        report["rounds"].append({
            "n": r["number"], "phase": f"{ph.interval_s:g}s/{ph.limit_mw:g}MW/{ph.max_orders}",
            "played": len(rr), "bot_error": " | ".join(x["error"] for x in rr if x["error"]),
            "decide_s": [x.get("decide_s") for x in rr], "feeds_s": [x.get("feeds_s") for x in rr],
            "accepted": len(ok), "rejected": [(b["status"], b["why"]) for b in puts if b["status"] != 200],
            "n_orders": last.get("n"), "bytes": last.get("bytes"), "max_count": last.get("max_count"),
            "max_mw": last.get("max_mw"), "min_slack_mw": last.get("min_slack_mw"),
            "to_deadline_s": round(last["to_deadline_s"], 2) if ok else None,
            "used_round_limits": bool(ok) and last["limit_mw"] == ph.limit_mw,
            "bot_requests": dict(Counter(e["path"].rsplit("/", 1)[-1] + ("_PUT" if e["method"] == "PUT" else "")
                                         for e in reqs)),
            "bot_429": sum(1 for e in reqs if e["status"] == 429),
        })
    for cat in ("combined", "market", "write"):
        report["rate"][cat] = {
            "bot_max_per_1s": window_max([e["t"] for e in bot_reqs if cat in e["cats"]]),
            "all_max_per_1s": window_max([e["t"] for e in game.log if cat in e["cats"]]),
            "bot_429": sum(1 for e in bot_reqs if e["status"] == 429 and cat in e["cats"]),
            "all_429": sum(1 for e in game.log if e["status"] == 429 and cat in e["cats"]),
        }
    report["rate"]["max_inflight"] = game.max_inflight
    (out_dir / "results" / f"{name}.json").write_text(json.dumps(report, indent=1, default=str))

    print(f"\n=== {name}  wall {wall:.0f}s  load {report['load_avg'][0]:.0f}  import {t_import:.1f}s")
    for x in report["rounds"]:
        print(f" r{x['n']} {x['phase']:<14} played={x['played']} acc={x['accepted']} rej={x['rejected']} "
              f"orders={x['n_orders']} maxcnt={x['max_count']} maxMW={x['max_mw']} slack={x['min_slack_mw']} "
              f"bytes={x['bytes']} decide_s={x['decide_s']} feeds_s={x['feeds_s']} left={x['to_deadline_s']}s "
              f"limits_ok={x['used_round_limits']} 429={x['bot_429']} req={x['bot_requests']} err={x['bot_error'][:160]!r}")
    print(" rate", json.dumps(report["rate"]))


if __name__ == "__main__":
    main()
