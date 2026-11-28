"""Submit random 1 MW orders once per open round. Replaces your team's entire book."""

from __future__ import annotations

import os
import random
import time

from sf_hackathon_client import APIError, GameClient, Order, SubmissionRequest


def play_round(client: GameClient, round_id: str) -> None:
    # Read the outlook and recent released data, including your results.
    brief = client.get_round_brief(round_id)
    data = client.get_round_data()
    print("Delivery day:", brief["delivery_day"], "latest window:", data["window_summary"])

    # Replace random orders with your strategy using brief and data.
    limits = brief["order_constraints"]
    orders = tuple(
        Order(
            delivery_utc=product,
            side=random.choice(("buy", "sell")),
            price_eur_mwh=random.uniform(limits["price_floor_eur_mwh"], limits["price_cap_eur_mwh"]),
            volume_mw=1.0,
        )
        for product in brief["products"]
    )

    # Replace the team's complete book for this round.
    current_orders = client.get_orders(round_id)
    submission = SubmissionRequest(expected_revision=current_orders["revision"], orders=orders)
    receipt = client.submit_orders(round_id, submission)
    print("Submitted:", receipt)


def main() -> None:
    api_url = os.environ.get("SF_HACKATHON_API_URL", "https://hackathon.ana.secfo.dev")
    api_key = os.environ["SF_HACKATHON_API_KEY"]

    with GameClient(api_url, api_key) as client:
        last_round_id = None
        print("Waiting for an active game.")
        while True:
            # Wait before checking for a new round and its released results.
            time.sleep(5)
            try:
                status = client.get_game_status()
                game = status["game"]
                if not game:
                    continue
                if game["state"] == "finished":
                    print("Game finished.")
                    break
                current_round = status["current_round"]
                if current_round and current_round["state"] == "open" and current_round["id"] != last_round_id:
                    # Call play_round once; GameClient handles its own bounded retries.
                    last_round_id = current_round["id"]
                    play_round(client, current_round["id"])
            except APIError as error:
                # Report errors and resume polling. A failed round stays skipped.
                print("Request failed; resuming status polling:", error)


if __name__ == "__main__":
    main()
