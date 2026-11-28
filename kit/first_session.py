"""Check access, trade one round, or read your results."""

from __future__ import annotations

import argparse
import getpass
import json
import math
import os
import time
from pathlib import Path
from uuid import UUID
from zoneinfo import ZoneInfo

import httpx

from sf_hackathon_client import APIError, GameClient, Order, SubmissionRequest, __version__, download_history

PUBLIC_URL = "https://hackathon.ana.secfo.dev"


def example_orders(brief: dict, data: dict) -> tuple[Order, ...]:
    """Use previous day-ahead prices as simple references, not price forecasts."""
    timezone = ZoneInfo(brief["market_timezone"])
    prices = {}
    for row in sorted(data["market"], key=lambda row: row["delivery_start"]):
        price = row["day_ahead_price_eur_mwh"]
        if price is not None and math.isfinite(price):
            prices[row["delivery_start"].astimezone(timezone).hour] = price
    limits = brief["order_constraints"]
    orders = []
    for product, side in zip(brief["products"][:2], ("buy", "sell"), strict=False):
        reference = prices.get(product.astimezone(timezone).hour)
        if reference is None:
            continue
        side_cap = limits.get(f"max_{side}_mw_per_product")
        orders.append(Order(
            delivery_utc=product,
            side=side,
            price_eur_mwh=max(limits["price_floor_eur_mwh"], min(limits["price_cap_eur_mwh"], reference)),
            volume_mw=1.0 if side_cap is None else min(1.0, side_cap),
        ))
    if len(orders) != 2:
        raise SystemExit("Missing previous day-ahead prices for the example products. No orders submitted.")
    return tuple(orders)


def open_round(client: GameClient, expected_game_id: str, wait: float) -> dict:
    deadline = time.monotonic() + wait
    while time.monotonic() < deadline:
        status = client.get_game_status()
        if not status.get("game") or str(status["game"]["id"]) != expected_game_id:
            raise SystemExit("The active game changed after the history download. No orders submitted; run again.")
        round_ = status.get("current_round")
        if round_ and round_["state"] == "open":
            remaining = (round_["submission_deadline"] - status["server_time"]).total_seconds()
            if remaining > 5:
                return round_
        if status.get("game") and status["game"]["state"] in {"stopped", "finished"}:
            raise SystemExit("This game is stopped or finished. Read results or check the schedule with organisers.")
        time.sleep(2)
    raise SystemExit("Timed out waiting for an open round. Check the schedule and pause state.")


def results(client: GameClient, round_id: str, wait: float, *, expected_close: float | None = None) -> dict:
    now = time.monotonic()
    expected_close = now if expected_close is None else max(now, expected_close)
    deadline = expected_close + wait
    while True:
        try:
            result = client.get_team_results(round_id)
            break
        except APIError as error:
            now = time.monotonic()
            if error.code != "results_not_ready" or now >= deadline:
                raise
            time.sleep(min(deadline - now, max(2, expected_close - now)))
    print("Your results:", json.dumps(result, default=str))
    print("Null PnL is not yet released. Run the results command again later.")
    return result


def run(client: GameClient, directory: Path, wait: float) -> None:
    team = client.get_team()
    print("Team:", team["name"])
    if team["read_only"]:
        raise SystemExit("This team is read-only. Ask organisers for a key that allows submissions.")
    summary = download_history(client, directory)
    print("History:", summary)

    # Choose a round after the download, which may span several real deadlines.
    round_ = open_round(client, str(summary.game_id), wait)
    round_id = round_["id"]
    brief = client.get_round_brief(round_id)
    data = client.get_round_data()
    if str(data.get("game_id")) != str(summary.game_id):
        raise SystemExit("The round data belongs to another game. No orders submitted; run again.")
    print("Round:", round_id, "delivery:", brief["delivery_day"])
    print("Order limits:", brief["order_constraints"])
    print("Released data cutoff:", data["as_of_simulated_at"])
    # These example orders may not fill.
    orders = example_orders(brief, data)
    current = client.get_orders(round_id)
    latest = client.get_game_status()
    target = latest.get("current_round")
    if (
        not latest.get("game")
        or str(latest["game"]["id"]) != str(summary.game_id)
        or not target
        or target["id"] != round_id
        or target["state"] != "open"
        or (target["submission_deadline"] - latest["server_time"]).total_seconds() <= 2
    ):
        raise SystemExit("The round changed or its deadline is too close. No orders submitted; try a later round.")
    expected_close = time.monotonic() + (target["submission_deadline"] - latest["server_time"]).total_seconds()
    request = SubmissionRequest(expected_revision=current["revision"], orders=orders)
    receipt = client.submit_orders(round_id, request)
    print("Accepted:", json.dumps(receipt, default=str))
    confirmed = client.get_orders(round_id)
    if confirmed["revision"] != receipt["revision"]:
        raise SystemExit("Another process replaced your accepted orders. Read current orders before continuing.")
    print("Confirmed revision:", confirmed["revision"], "orders:", len(confirmed["orders"]))
    print("Read these results later with: python first_session.py results --round-id", round_id)
    results(client, round_id, wait, expected_close=expected_close)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--api-url", default=os.environ.get("SF_HACKATHON_API_URL", PUBLIC_URL),
        help="API address; defaults to SF_HACKATHON_API_URL or the public event API",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check", help="Check client imports and public API access")
    exercise = commands.add_parser(
        "run", help="Download history and replace your team's entire book with two orders of up to 1 MW"
    )
    exercise.add_argument("--data-dir", type=Path, default=Path("history"), help="History root; default: history")
    exercise.add_argument(
        "--wait-seconds", type=float, default=180,
        help="Wait for an open round and allow this long for results after its deadline (default: 180)",
    )
    inspect = commands.add_parser("results", help="Read your results for a round")
    inspect.add_argument("--round-id", type=UUID, required=True, help="Round UUID from the submission")
    inspect.add_argument("--wait-seconds", type=float, default=0, help="Wait for results; default: 0 (one check)")
    args = parser.parse_args()
    if args.command == "check":
        try:
            response = httpx.get(args.api_url.rstrip("/") + "/healthz", timeout=10, follow_redirects=False)
            if response.status_code != 200 or response.json() != {"status": "ok"}:
                raise ValueError("Unexpected health response")
        except (httpx.HTTPError, ValueError):
            raise SystemExit(
                "Cannot reach the public API. Check the URL, internet access and Wi-Fi login page."
            ) from None
        print(f"Client {__version__} ready. Game API reachable.")
        return
    if args.wait_seconds < 0 or args.wait_seconds > 900:
        parser.error("--wait-seconds must be between 0 and 900")
    key = (os.environ.get("SF_HACKATHON_API_KEY") or getpass.getpass("Team API key (hidden): ")).strip()
    try:
        with GameClient(args.api_url, key) as client:
            if args.command == "run":
                run(client, args.data_dir, args.wait_seconds)
            else:
                results(client, str(args.round_id), args.wait_seconds)
    except APIError as error:
        raise SystemExit(str(error)) from None


if __name__ == "__main__":
    main()
