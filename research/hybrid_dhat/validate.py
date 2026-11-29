"""Check clear_book == impact.clear_with_order for single orders; and the own-removal residual."""
import sys, numpy as np, pandas as pd
sys.argv = [sys.argv[0], sys.argv[1], "x"]
import reclear as R
c = pd.read_parquet(f"{R.D}/day_ahead_curves.parquet", filters=[("delivery_utc", ">=", pd.Timestamp("2025-12-01", tz="UTC")), ("delivery_utc", "<", pd.Timestamp("2025-12-03", tz="UTC"))])
rng = np.random.default_rng(0); bad = n = 0
for k, g in c.groupby("delivery_utc"):
    g = g.sort_values("price_eur_mwh"); P, S, De = (g[x].to_numpy() for x in ("price_eur_mwh", "cumulative_supply_mw", "cumulative_demand_mw"))
    p0 = R.imp.clear(P, S, De)[0]
    for side in ("buy", "sell"):
        for _ in range(20):
            lim = None if rng.random() < .2 else float(p0 + rng.normal(0, 15)) if rng.random() < .8 else float(p0)
            v = float(rng.uniform(1, 180))
            a = R.imp.clear_with_order(P, S, De, side, v, lim); b = R.clear_book(P, S, De, side, [(lim, v)])
            n += 1; bad += not (np.isclose(a[0], b[0]) and np.isclose(a[1], b[1], atol=1e-6))
print("single-order checks", n, "mismatches", bad)
