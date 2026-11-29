"""Read-only night watchdog for the live bot. Never touches the API, the key or sf-bot.

Every 10 s reads runs/live/{bot,pnl,leaderboard}.jsonl and `systemctl --user is-active
sf-bot sf-pnl`, prints `ALERT <reason> <detail>` (same reason at most once per 5 min) and
`OK resolved <reason>` when a problem clears. Pure checks live in `check()`; I/O is in main().
Run: python3 -u bot/watchdog.py   (stdlib only, does not import anything from bot/)
"""
from __future__ import annotations

import json
import statistics
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

LIVE = Path(__file__).resolve().parent.parent / "runs" / "live"
CET = ZoneInfo("Europe/Prague")
SERVICES = ("sf-bot", "sf-pnl")
LOOP_S = 10
REPEAT_S = 300
STALE_FACTOR = 2.5
LADDER_FROM_CET = (0, 5)  # after 00:05 CET expect > 24 orders (10 per side and product)
MAX_ORDERS_BEFORE_MIDNIGHT = 48  # 1 per side and product
SUM_N, SUM_K = 20, 3.0  # after 00:00 CET: sum of last 20 rounds < -3 x median|pnl| x sqrt(20)
LOW_FILL, LOW_FILL_N = 0.3, 5  # after 00:00 CET: fill_rate < 0.3 in 5 rounds in a row


def parse_utc(s: str) -> datetime:
    return datetime.fromisoformat(s).astimezone(timezone.utc)


def round_seconds(now: datetime) -> int:
    """Round length by CET wall clock: 60 s before 00:00, 30 s 00:00-04:00, 20 s from 04:00."""
    t = now.astimezone(CET)
    if t.hour >= 12:  # evening of the first night
        return 60
    return 30 if t.hour < 4 else 20


def after_midnight(ts: datetime) -> bool:
    return ts.astimezone(CET).hour < 12


def after_ladder_switch(ts: datetime) -> bool:
    t = ts.astimezone(CET)
    return t.hour < 12 and (t.hour, t.minute) >= LADDER_FROM_CET


def check_services(states: dict[str, str]) -> dict[str, str]:
    return {f"service_{name}": f"{name} is {state}" for name, state in states.items() if state != "active"}


def check_bot(rows: list[dict], now: datetime) -> dict[str, str]:
    if not rows:
        return {"bot_no_rows": "bot.jsonl is empty or unreadable"}
    last = rows[-1]
    ts = parse_utc(last["utc"])
    tag = f"day={last.get('day')} utc={last['utc']}"
    out: dict[str, str] = {}
    err = (last.get("error") or "").strip()
    if err:
        out["bot_error"] = f"{tag} error={err!r}"
    if "submit " in err:
        out["submit_rejected"] = f"{tag} {err!r}"
    n = last.get("n_orders")
    if not n:
        out["zero_orders"] = f"{tag} n_orders={n}"
    elif after_ladder_switch(ts) and n <= 24:
        out["orders_limit"] = f"{tag} n_orders={n} after 00:05 CET (expected > 24, ladder up to 10/side/product)"
    elif not after_ladder_switch(ts) and n > MAX_ORDERS_BEFORE_MIDNIGHT:
        out["orders_limit"] = f"{tag} n_orders={n} > {MAX_ORDERS_BEFORE_MIDNIGHT} before 00:00 CET"
    if last.get("revision") is None:
        out["no_revision"] = f"{tag} revision missing" + (" (dry_run)" if last.get("dry_run") else "")
    age = (now - ts).total_seconds()
    limit = STALE_FACTOR * round_seconds(now)
    if age > limit:
        out["stale"] = f"last bot.jsonl row {age:.0f}s old > {limit:.0f}s ({tag})"
    return out


def check_pnl(rows: list[dict]) -> dict[str, str]:
    pnl = [float(r["pnl_eur"]) for r in rows if r.get("pnl_eur") is not None]
    out: dict[str, str] = {}
    if len(pnl) >= 11:
        last, prev = pnl[-1], pnl[-31:-1]
        med = statistics.median(abs(x) for x in prev)
        if last < -3 * med:
            out["pnl_drop"] = f"day={rows[-1].get('day')} pnl={last:+.0f} < -3x median|pnl| {med:.0f} (last {len(prev)})"
    if len(pnl) >= 10:
        s = sum(pnl[-10:])
        if s < 0:
            out["pnl_sum10"] = f"sum of last 10 rounds {s:+.0f} EUR (through day={rows[-1].get('day')})"
    night = [r for r in rows if r.get("submitted_utc") and after_midnight(parse_utc(r["submitted_utc"]))]
    vals = [float(r["pnl_eur"]) for r in night if r.get("pnl_eur") is not None][-SUM_N:]
    if len(vals) == SUM_N:
        med = statistics.median(abs(x) for x in vals)
        limit = -SUM_K * med * SUM_N ** 0.5
        if sum(vals) < limit:
            out["pnl_sum20"] = f"sum of last {SUM_N} night rounds {sum(vals):+.0f} < {limit:.0f} (-3x median|pnl| {med:.0f} x sqrt20)"
    fills = [r.get("fill_rate") for r in night][-LOW_FILL_N:]
    if len(fills) == LOW_FILL_N and all(f is not None and f < LOW_FILL for f in fills):
        out["low_fill"] = f"fill_rate < {LOW_FILL} in last {LOW_FILL_N} night rounds: {[round(f, 2) for f in fills]}"
    return out


def check_board(rows: list[dict], now: datetime) -> dict[str, str]:
    recent = [r for r in rows if r.get("rank") is not None and now - parse_utc(r["utc"]) <= timedelta(hours=1)]
    if not recent:
        return {}
    best, cur = min(r["rank"] for r in recent), recent[-1]["rank"]
    if cur - best >= 2:
        return {"rank_drop": f"rank {cur} vs best {best} in last hour (as_of {recent[-1].get('as_of')})"}
    return {}


def check(bot: list[dict], pnl: list[dict], board: list[dict], states: dict[str, str], now: datetime) -> dict[str, str]:
    return {**check_services(states), **check_bot(bot, now), **check_pnl(pnl), **check_board(board, now)}


def step(state: dict[str, float], problems: dict[str, str], now_s: float) -> tuple[dict[str, float], list[str]]:
    """Dedup: alert a reason when new or every REPEAT_S; print resolved when it disappears."""
    lines, new = [], {}
    for reason, detail in problems.items():
        last = state.get(reason)
        if last is None or now_s - last >= REPEAT_S:
            lines.append(f"ALERT {reason} {detail}")
            new[reason] = now_s
        else:
            new[reason] = last
    lines += [f"OK resolved {reason}" for reason in state if reason not in problems]
    return new, lines


# ---- I/O edge ----
def read_jsonl(path: Path, tail: int | None = None) -> list[dict]:
    try:
        lines = path.read_text().splitlines()
    except OSError:
        return []
    rows = []
    for line in lines[-tail:] if tail else lines:
        try:
            rows.append(json.loads(line))
        except ValueError:
            pass  # half-written last line
    return rows


def service_states() -> dict[str, str]:
    out = {}
    for name in SERVICES:
        try:
            r = subprocess.run(["systemctl", "--user", "is-active", name], capture_output=True, text=True, timeout=5)
            out[name] = r.stdout.strip() or f"unknown(rc={r.returncode})"
        except Exception as exc:  # noqa: BLE001
            out[name] = f"check failed: {exc}"
    return out


def snapshot(now: datetime) -> dict[str, str]:
    return check(read_jsonl(LIVE / "bot.jsonl", 5), read_jsonl(LIVE / "pnl.jsonl", 40),
                 read_jsonl(LIVE / "leaderboard.jsonl", 200), service_states(), now)


def main() -> None:
    if "--once" in sys.argv:
        for reason, detail in snapshot(datetime.now(timezone.utc)).items():
            print(f"ALERT {reason} {detail}")
        return
    state: dict[str, float] = {}
    print(f"{datetime.now(timezone.utc).isoformat(timespec='seconds')} watchdog start", flush=True)
    while True:
        t0 = time.monotonic()
        try:
            state, lines = step(state, snapshot(datetime.now(timezone.utc)), time.monotonic())
        except Exception as exc:  # noqa: BLE001
            state, lines = step(state, {"watchdog_error": f"{type(exc).__name__}: {exc}"}, time.monotonic())
        stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
        for line in lines:
            print(f"{line} [{stamp}]", flush=True)
        time.sleep(max(1.0, LOOP_S - (time.monotonic() - t0)))


if __name__ == "__main__":
    main()
