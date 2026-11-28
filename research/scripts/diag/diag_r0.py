import json, os, sys, time
from datetime import date
sys.path.insert(0, "kit")
from sf_hackathon_client import GameClient
R = "98cbe524-abcf-425a-b3ca-a075577cfb82"
D = "runs/live/diag"
d0, d1 = date(2025, 1, 1), date(2025, 1, 2)
calls = {
    "team_results_r0": lambda c: c.get_team_results(R),
    "results_r0": lambda c: c.get_results(R),
    "orders_r0": lambda c: c.get_orders(R),
    "score": lambda c: c.get_score(),
    "leaderboard": lambda c: c.get_leaderboard(),
    "curves_r0": lambda c: c.get_day_ahead_curves(delivery_from=d0, delivery_to=d1),
    "round_data_r0": lambda c: c.get_round_data(delivery_from=d0, delivery_to=d1),
    "brief_r0": lambda c: c.get_round_brief(R),
}
with GameClient("https://hackathon.ana.secfo.dev", os.environ["SF_HACKATHON_API_KEY"], timeout=5, max_retries=1) as c:
    for name, f in calls.items():
        try:
            out = f(c); ok = "ok"
        except Exception as e:
            out = {"error": f"{type(e).__name__}: {e}"}; ok = out["error"]
        json.dump(out, open(f"{D}/{name}.json", "w"), default=str, indent=1)
        print(name, ok, list(out)[:12] if isinstance(out, dict) else type(out))
        time.sleep(0.3)
