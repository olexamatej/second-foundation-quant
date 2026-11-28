"""Read-only PnL monitor: one row per settled round in runs/live/pnl.jsonl, leaderboard snapshots every ~2 min.

  systemd-run --user --unit=sf-pnl ... uv run python -u bot/pnl_watch.py

Only GET calls, at most ~1 per second, so the bot keeps the rate-limit headroom. Round ids come from
runs/live/bot.jsonl (the rounds the bot submitted); a round is logged once its team results are complete.
"""

from __future__ import annotations

import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "kit"))

from sf_hackathon_client import APIError, GameClient  # noqa: E402

LIVE = ROOT / "runs" / "live"
BOT, PNL, BOARD = LIVE / "bot.jsonl", LIVE / "pnl.jsonl", LIVE / "leaderboard.jsonl"
SWAP_UTC = "2026-11-28T19:33:00"  # bot/strategy.py -> strategy_v2 from this round on
GAP_S, LOOP_S, BOARD_S = 1.0, 20.0, 120.0


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def submitted_rounds() -> dict[str, dict]:
    """Last bot row per round (the accepted book)."""
    out: dict[str, dict] = {}
    for line in BOT.read_text().splitlines() if BOT.exists() else []:
        r = json.loads(line)
        if r.get("revision") is not None and not r.get("dry_run"):
            out[r["round"]] = r
    return out


def logged_rounds() -> set[str]:
    return {json.loads(x)["round"] for x in PNL.read_text().splitlines()} if PNL.exists() else set()


def round_row(tr: dict, bot_row: dict) -> dict:
    s = tr["score"]
    return {
        "round": tr["round_id"], "day": bot_row.get("day"), "submitted_utc": bot_row.get("utc"),
        "strategy": bot_row.get("strategy") or ("v2" if bot_row.get("utc", "") >= SWAP_UTC else "v0"),
        "revision": tr.get("revision"),
        "pnl_eur": s.get("pnl_eur"), "traded_mwh": s.get("traded_mwh"), "hit_rate": s.get("hit_rate"),
        "fill_rate": s.get("fill_rate"), "n_orders": s.get("n_orders"), "voided_by": tr.get("voided_by"),
        "hours": [
            {"hour": str(o["delivery_utc"])[11:13], "side": o["side"], "price": o["price_eur_mwh"],
             "mw": o["volume_mw"], "filled": o.get("filled_mw"), "da": o.get("day_ahead_price_eur_mwh"),
             "realised": o.get("realised_price_eur_mwh"), "pnl": o.get("pnl_eur")}
            for o in tr.get("orders", [])
        ],
        "logged_utc": now(),
    }


def append(path: Path, row: dict) -> None:
    with path.open("a") as f:
        f.write(json.dumps(row, default=str) + "\n")


def main() -> None:
    last_board = 0.0
    with GameClient("https://hackathon.ana.secfo.dev", os.environ["SF_HACKATHON_API_KEY"], timeout=5.0,
                    max_retries=1, max_retry_delay=1.0) as c:
        while True:
            t0 = time.monotonic()
            try:
                done = logged_rounds()
                for rid, bot_row in submitted_rounds().items():
                    if rid in done:
                        continue
                    time.sleep(GAP_S)
                    try:
                        tr = c.get_team_results(rid)
                    except APIError as exc:
                        print(f"{now()} {rid[:8]} not ready: {exc.status_code} {exc.code}")
                        continue
                    if not tr.get("score", {}).get("pnl_complete"):
                        continue
                    row = round_row(tr, bot_row)
                    append(PNL, row)
                    print(f"{now()} {row['day']} {row['strategy']} pnl={row['pnl_eur']:+.2f}")
                if time.monotonic() - last_board >= BOARD_S:
                    time.sleep(GAP_S)
                    s = c.get_score()
                    time.sleep(GAP_S)
                    lb = c.get_leaderboard()
                    append(BOARD, {
                        "utc": now(), "as_of": s.get("as_of_simulated_at"), "rank": s.get("rank"),
                        "pnl_eur": s.get("released_pnl_eur"), "total_teams": lb.get("total_teams"),
                        "top5": [(e["rank"], e["team_name"], round(e["released_pnl_eur"], 2))
                                 for e in lb.get("entries", [])[:5]],
                    })
                    last_board = time.monotonic()
            except Exception as exc:  # keep monitoring through transient API or file errors
                print(f"{now()} error: {type(exc).__name__}: {exc}")
            time.sleep(max(1.0, LOOP_S - (time.monotonic() - t0)))


if __name__ == "__main__":
    main()
