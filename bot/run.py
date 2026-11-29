"""Live bot: one book per round before its deadline; an empty book (0 PnL) when anything fails.

  export SF_HACKATHON_API_KEY=...
  uv run python bot/run.py [--history data/history] [--dry-run]

One order writer per team: run it on one machine only. Edit bot/strategy.py while it runs; the next
round re-imports it (a broken edit keeps the previous version). Log: runs/live/bot.jsonl.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import os
import signal
import sys
import time
import traceback
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "kit"))
sys.path.insert(0, str(ROOT))

from sf_hackathon_client import APIError, GameClient, Order, SubmissionRequest  # noqa: E402

import bot.strategy as strategy  # noqa: E402
from bot import post_loss_size  # noqa: E402

URL = os.environ.get("SF_HACKATHON_API_URL", "https://hackathon.ana.secfo.dev")
LOG = ROOT / "runs" / "live" / "bot.jsonl"
SAFETY_S = 3.0  # submit at least this long before the deadline
FEEDS_MAX_S = 6.0  # hard cap on the forecasts + outage-notices fetch per round
DECIDE_RESERVE_S = 5.0  # time kept for decide (first v2 fit with feeds ~2-4 s) and submit


class Late(BaseException):
    pass


def _alarm(_s: int, _f: Any) -> None:
    raise Late()


def load_history(root: Path) -> pd.DataFrame:
    """Spreads (+ DA as `da`) from the historical prices_hourly parquet files (newest archive under `root`)."""
    files = sorted(root.glob("*/prices_hourly/*.parquet"))
    if not files:
        print(f"no history under {root}; starting from live data only")
        return pd.DataFrame(columns=["delivery_utc", "spread", "da"])
    newest = max({f.parents[1] for f in files}, key=lambda p: p.stat().st_mtime)
    df = pd.concat([pd.read_parquet(f) for f in sorted(newest.glob("prices_hourly/*.parquet"))])
    out = pd.DataFrame({
        "delivery_utc": pd.to_datetime(df["delivery_utc"], utc=True),
        "spread": df["realised_price_eur_mwh"] - df["day_ahead_price_eur_mwh"],
        "da": df["day_ahead_price_eur_mwh"],
    })
    print(f"history: {len(out)} hourly rows from {newest.name[:12]}, last {out['delivery_utc'].max()}")
    return out


def merge_pnl_log(spreads: pd.DataFrame, path: Path = ROOT / "runs" / "live" / "pnl.jsonl") -> pd.DataFrame:
    """Add settled live hours from the PnL monitor's log, so a restart keeps the live trailing spreads.

    Round data only covers the last three delivery days; without this, recent_h14/h60 fall back to 0 for weeks."""
    rows, bad = [], 0
    try:
        lines = path.read_text().splitlines()
    except Exception as exc:  # the bot still runs on history + round data
        print(f"pnl log not merged: {type(exc).__name__}: {exc}")
        return spreads
    for line in lines:  # one bad (e.g. half-written) line skips only itself
        try:
            r = json.loads(line)
            if r.get("voided_by"):
                continue
            new = [{"delivery_utc": pd.Timestamp(f"{r['day']} {x['hour']}:00", tz="UTC"),
                    "spread": x["realised"] - x["da"], "da": x["da"]}
                   for x in r.get("hours", []) if x.get("realised") is not None and x.get("da") is not None]
            rows += new
        except Exception:
            bad += 1
    if bad:
        print(f"pnl log: {bad} bad lines skipped")
    if not rows:
        return spreads
    both = pd.concat([spreads, pd.DataFrame(rows)], ignore_index=True)
    out = both.drop_duplicates("delivery_utc", keep="last").sort_values("delivery_utc", ignore_index=True)
    print(f"pnl log: {len(rows)} live hours merged, last {out['delivery_utc'].max()}")
    return out


def merge_live(spreads: pd.DataFrame, data: dict[str, Any]) -> pd.DataFrame:
    """Add released live market rows (settlement - DA, and DA) to the spread table, newest value wins."""
    rows = [
        {"delivery_utc": pd.Timestamp(r["delivery_start"]).tz_convert("UTC"),
         "spread": r["settlement_price_eur_mwh"] - r["day_ahead_price_eur_mwh"],
         "da": r["day_ahead_price_eur_mwh"]}
        for r in data.get("market", [])
        if r.get("realised_available") and r.get("settlement_price_eur_mwh") is not None
        and r.get("day_ahead_price_eur_mwh") is not None
    ]
    if not rows:
        return spreads
    both = pd.concat([spreads, pd.DataFrame(rows)], ignore_index=True)
    return both.drop_duplicates("delivery_utc", keep="last").sort_values("delivery_utc", ignore_index=True)


def clip(orders: list[dict[str, Any]], lim: dict[str, Any], products: set) -> tuple[Order, ...]:
    """Enforce price bounds, per-product side MW sums and order counts; drop unknown products."""
    lo, hi = lim["price_floor_eur_mwh"], lim["price_cap_eur_mwh"]
    max_n = lim.get("max_orders_per_side_per_product") or 1
    used: dict[tuple, float] = {}
    count: dict[tuple, int] = {}
    out = []
    for o in orders:
        key = (o["delivery_utc"], o["side"])
        if o["delivery_utc"] not in products or count.get(key, 0) >= max_n:
            continue
        cap = float(lim.get(f"max_{o['side']}_mw_per_product") or 0.0)
        vol = min(float(o["volume_mw"]), cap - used.get(key, 0.0))
        if vol <= 0:
            continue
        used[key] = used.get(key, 0.0) + vol
        count[key] = count.get(key, 0) + 1
        out.append(Order(o["delivery_utc"], o["side"], min(hi, max(lo, float(o["price_eur_mwh"]))), vol))
    return tuple(out)


def fetch_feeds(client: GameClient, day: date | str) -> tuple[list, list]:
    """Forecast runs for the delivery day and outage-notice revisions from D-1 (outages ending between the
    D-1 12:00 gate and midnight feed returning_outage_mw for every hour of D). Two market-data reads."""
    d = date.fromisoformat(day) if isinstance(day, str) else day
    fc = client.get_forecasts(delivery_from=d, delivery_to=d + timedelta(days=1))["rows"]
    nt = client.get_outage_notices(delivery_from=d - timedelta(days=1), delivery_to=d + timedelta(days=1))["rows"]
    return list(fc), list(nt)


def warm_model() -> None:
    """Fit v2 before the first round. A cold fit takes 5-13 s under load, and the round's SIGALRM can abort it in a
    20 s round; lru_cache then stays empty and every following round aborts again (empty books)."""
    t = time.monotonic()
    try:
        from bot import _v2_core as core, strategy_v2

        t_end = int(core.training_arrays()["t"].max()) + 1  # live days: cutoff = min(gate, t_end) = t_end
        for extras in (True, False):  # with feeds and without (feeds failure)
            core.fitted(t_end, extras, strategy_v2.LAM)
        print(f"model warm in {time.monotonic() - t:.1f}s")
        warm_strategy()
    except Exception as exc:  # the round loop still works cold
        print(f"warm-up failed, first round fits cold: {type(exc).__name__}: {exc}")


_warmed: tuple[str, str] = ("", "")  # (source hash of bot/strategy.py last warmed, name it returned)


def strategy_hash() -> str:
    try:
        return hashlib.sha256((ROOT / "bot" / "strategy.py").read_bytes()).hexdigest()[:12]
    except Exception:
        return ""


def warm_strategy() -> str:
    """Call strategy.warm() once per distinct bot/strategy.py source (startup and after each hot swap), so a newly
    imported module fits before decide instead of inside it. Returns the active strategy's name for the log."""
    global _warmed
    h = strategy_hash()
    if h and h == _warmed[0]:
        return _warmed[1]
    name = getattr(strategy, "NAME", "") or "?"
    if hasattr(strategy, "warm"):
        t = time.monotonic()
        name = str(strategy.warm() or name)
        print(f"strategy {name} warm in {time.monotonic() - t:.1f}s")
    _warmed = (h, name)
    return name


def fallback_book(brief: dict[str, Any], spreads: pd.DataFrame) -> tuple[Order, ...]:
    """v0's book (never calls bot.strategy), for a resubmit after a rejected main book."""
    from bot import strategy_v0
    return clip(strategy_v0.decide(brief, spreads), brief["order_constraints"], set(brief["products"]))


def play(client: GameClient, rnd: dict[str, Any], status: dict[str, Any], spreads: pd.DataFrame,
         dry: bool) -> tuple[pd.DataFrame, dict[str, Any]]:
    global strategy
    deadline = rnd["submission_deadline"]
    left = lambda: (deadline - status["server_time"]).total_seconds() - (time.monotonic() - t0)  # noqa: E731
    t0 = time.monotonic()
    row: dict[str, Any] = {"round": str(rnd["id"]), "error": ""}
    round_data = {}
    try:
        round_data = client.get_round_data()
        spreads = merge_live(spreads, round_data)
    except Exception as exc:
        row["error"] += f"data: {exc}; "
    brief = client.get_round_brief(rnd["id"])
    row["day"] = str(brief.get("delivery_day"))
    signal.signal(signal.SIGALRM, _alarm)
    feeds_budget = min(FEEDS_MAX_S, left() - SAFETY_S - DECIDE_RESERVE_S)
    if feeds_budget < 0.5:
        row["error"] += "feeds skipped, no time; "
    else:
        tf = time.monotonic()
        try:  # outer try also catches a Late that fires while the inner finally runs
            try:
                signal.setitimer(signal.ITIMER_REAL, feeds_budget)
                fc, nt = fetch_feeds(client, brief["delivery_day"])
            finally:
                signal.setitimer(signal.ITIMER_REAL, 0)
            brief["_forecasts"], brief["_notices"] = fc, nt  # both or neither
            row["feeds"] = f"{len(fc)}/{len(nt)}"
        except Late:
            row["error"] += f"feeds over {feeds_budget:.1f}s, book without feeds; "
        except Exception as exc:
            row["error"] += f"feeds: {type(exc).__name__}: {exc}, book without feeds; "
        row["feeds_s"] = round(time.monotonic() - tf, 2)
    try:
        strategy = importlib.reload(strategy)
    except Exception as exc:
        row["error"] += f"reload kept old strategy: {exc}; "
    if getattr(strategy, "FUEL_LIMITS", False):
        fuel_status = {"mode": "no_forecast"}
        row["fuel_anchor"] = brief["_fuel_status"] = fuel_status
        game = status.get("game") or {}
        brief["_fuel_game"] = [str(game.get("id")), game.get("history_revision")]
        quote_budget = min(1.0, left() - SAFETY_S - DECIDE_RESERVE_S)
        if quote_budget >= 0.25:
            try:
                signal.setitimer(signal.ITIMER_REAL, quote_budget)
                delivery = date.fromisoformat(str(brief["delivery_day"]))
                quotes = client.get_commodity_quotes(delivery_from=delivery, delivery_to=delivery + timedelta(days=1))
                brief["_fuel_quotes"] = quotes["rows"]
            except Late:
                fuel_status["feed"] = "timeout"
            except Exception as exc:
                fuel_status["feed"] = type(exc).__name__
            finally:
                signal.setitimer(signal.ITIMER_REAL, 0)
        else:
            fuel_status["feed"] = "skipped"
    loss = None
    if getattr(strategy, "POST_LOSS_SIZE", False):
        loss = post_loss_size.previous_loss(round_data, brief)
        row["post_loss_pnl_eur"] = loss
        row["order_size_factor"] = post_loss_size.SIZE_FACTOR if loss is not None else 1.0
    orders: tuple[Order, ...] = ()
    budget = max(1, int(left() - SAFETY_S - 2))
    signal.alarm(budget)
    try:
        try:
            row["strategy"] = warm_strategy()
        except Exception as exc:  # decide still runs (cold)
            row["error"] += f"warm: {type(exc).__name__}: {exc}; "
        orders = clip(strategy.decide(brief, spreads), brief["order_constraints"], set(brief["products"]))
        orders = post_loss_size.resize(orders, brief["order_constraints"], loss)
    except Late:
        row["error"] += f"strategy over {budget}s, empty book; "
    except Exception as exc:
        row["error"] += f"strategy: {type(exc).__name__}: {exc}, empty book; "
    finally:
        signal.alarm(0)
    row.update(n_orders=len(orders),
               net_mw=sum(o.volume_mw * (1 if o.side == "buy" else -1) for o in orders),
               decide_s=round(time.monotonic() - t0, 2))
    if dry:
        row["dry_run"] = True
        return spreads, row
    ts = time.monotonic()
    row["left_s"] = round(left(), 1)
    rev = client.get_orders(rnd["id"])["revision"]
    fell_back = False
    for attempt in range(3):
        if left() < 0.5:
            row["error"] += "deadline passed before submit; "
            break
        if attempt and left() < 3.0:
            row["error"] += "no time to retry submit; "
            break
        try:
            receipt = client.submit_orders(rnd["id"], SubmissionRequest(expected_revision=rev, orders=orders))
            row["revision"] = receipt.get("revision")
            break
        except APIError as exc:
            row["error"] += f"submit {exc.status_code} {exc.code}; "
            if exc.status_code == 422 and exc.code != "round_not_ready" and not fell_back:
                try:
                    orders = post_loss_size.resize(fallback_book(brief, spreads), brief["order_constraints"], loss)
                    fell_back = True
                    row["error"] += f"resubmitting v0 book ({len(orders)}); "
                    row["n_orders"] = len(orders)
                    continue
                except Exception as e2:
                    row["error"] += f"v0 fallback: {type(e2).__name__}: {e2}; "
                    break
            if exc.status_code in (409, 422, 429) and exc.code != "round_not_ready":
                break
    row["submit_s"] = round(time.monotonic() - ts, 2)
    return spreads, row


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--history", type=Path, default=ROOT / "data" / "history")
    ap.add_argument("--dry-run", action="store_true", help="Compute books, never submit")
    args = ap.parse_args()
    spreads = load_history(args.history)
    spreads = merge_pnl_log(spreads)
    warm_model()
    LOG.parent.mkdir(parents=True, exist_ok=True)
    last = None
    with GameClient(URL, os.environ["SF_HACKATHON_API_KEY"], timeout=2.0, max_retries=1,
                    max_retry_delay=1.0) as client:
        print(f"team: {client.get_team().get('name', '?')}  log: {LOG}")
        while True:
            try:
                status = client.get_game_status()
                game, rnd = status.get("game"), status.get("current_round")
                if game and game["state"] == "finished":
                    print("game finished")
                    return
                if rnd and rnd["state"] == "open" and rnd["id"] != last:
                    spreads, row = play(client, rnd, status, spreads, args.dry_run)
                    last = rnd["id"]  # set after play, so a failed brief/orders read retries this round
                    row["utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
                    with LOG.open("a") as f:
                        f.write(json.dumps(row, default=str) + "\n")
                    print(f"{row['utc']} day={row.get('day')} orders={row['n_orders']} net={row['net_mw']:+g}MW "
                          f"{row['decide_s']}s {row['error']}")
            except APIError as exc:
                print(f"API error, continuing: {exc}")
            except Exception:
                traceback.print_exc()
            time.sleep(0.5)


if __name__ == "__main__":
    main()
