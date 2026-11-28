"""Read-only PnL monitor: changed round results in runs/live/pnl.jsonl, leaderboard snapshots every ~2 min.

  systemd-run --user --unit=sf-pnl ... uv run python -u bot/pnl_watch.py

Round IDs come from the bot log and the live index. Set SF_MARKET_DB if the
indexer runs in another checkout. Only GET calls, at most ~1 per second.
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
sys.path.insert(0, str(ROOT))

from sf_hackathon_client import APIError, GameClient  # noqa: E402
from sf_harness.market_index import connect  # noqa: E402

LIVE = ROOT / "runs" / "live"
BOT, PNL, BOARD = LIVE / "bot.jsonl", LIVE / "pnl.jsonl", LIVE / "leaderboard.jsonl"
MARKET_DB = Path(os.environ.get("SF_MARKET_DB", ROOT / "data" / "market_index" / "live.sqlite3"))
GAP_S, LOOP_S, BOARD_S = 1.0, 20.0, 120.0


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def submitted_rounds() -> dict[str, dict]:
    """Latest observed order revision per round, including books submitted outside the bot."""
    out: dict[str, dict] = {}
    for line in BOT.read_text().splitlines() if BOT.exists() else []:
        r = json.loads(line)
        if r.get("revision") is not None and not r.get("dry_run"):
            out[r["round"]] = r
    if not MARKET_DB.is_file():
        return out
    with connect(MARKET_DB) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name = 'order_books'").fetchone():
            return out
        for row in db.execute(
            "SELECT b.round_id, json_extract(b.payload_json, '$.revision') AS revision,"
            " json_extract(b.payload_json, '$.accepted_at') AS accepted_at,"
            " COALESCE(json_extract(w.payload_json, '$.delivery_day'), f.delivery_day,"
            " substr(json_extract(b.payload_json, '$.orders[0].delivery_utc'), 1, 10)) AS day"
            " FROM order_books b JOIN games g USING (game_id, history_revision)"
            " LEFT JOIN round_windows w USING (game_id, round_id, history_revision)"
            " LEFT JOIN briefs f USING (game_id, round_id, history_revision)"
            " WHERE json_extract(b.payload_json, '$.revision') > 0"
        ):
            bot = out.get(row["round_id"], {})
            if row["revision"] > bot.get("revision", 0):
                out[row["round_id"]] = {
                    "revision": row["revision"], "day": row["day"] or bot.get("day"), "utc": row["accepted_at"],
                }
    return out


def logged_rounds() -> dict[str, dict]:
    rows = (json.loads(line) for line in PNL.read_text().splitlines()) if PNL.exists() else ()
    return {row["round"]: row for row in rows}


def round_row(tr: dict, bot_row: dict) -> dict:
    s = tr["score"]
    return {
        "round": tr["round_id"], "day": bot_row.get("day"), "submitted_utc": bot_row.get("utc"),
        "strategy_fingerprint": bot_row.get("strategy_fingerprint") if tr.get("revision") == bot_row.get("revision") else None,
        "revision": tr.get("revision"), "complete": bool(s.get("pnl_complete")),
        "pnl_eur": s.get("pnl_eur"), "traded_mwh": s.get("traded_mwh"), "hit_rate": s.get("hit_rate"),
        "fill_rate": s.get("fill_rate"), "n_orders": s.get("n_orders"), "voided_by": tr.get("voided_by"),
        "hours": [
            {"hour": str(o["delivery_utc"])[11:13], "delivery_utc": str(o["delivery_utc"]),
             "side": o["side"], "price": o["price_eur_mwh"],
             "mw": o["volume_mw"], "filled": o.get("filled_mw"), "da": o.get("day_ahead_price_eur_mwh"),
             "realised": o.get("realised_price_eur_mwh"), "pnl": o.get("pnl_eur")}
            for o in tr.get("orders", [])
        ],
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
                    previous = done.get(rid)
                    if previous and (previous.get("complete", True) or previous.get("voided_by")) and (
                        previous.get("revision") or 0
                    ) >= bot_row["revision"]:
                        continue
                    time.sleep(GAP_S)
                    try:
                        tr = c.get_team_results(rid)
                    except APIError as exc:
                        print(f"{now()} {rid[:8]} not ready: {exc.status_code} {exc.code}")
                        continue
                    if not tr.get("score"):
                        continue
                    row = round_row(tr, bot_row)
                    if previous and row == {key: value for key, value in previous.items() if key != "logged_utc"}:
                        continue
                    append(PNL, {**row, "logged_utc": now()})
                    print(f"{now()} {row['day']} complete={row['complete']} pnl={row['pnl_eur']}")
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
