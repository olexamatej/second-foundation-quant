"""Gate-time curve term: E[re-clear price move | expected short] on an hour's DA curve (pure functions + I/O main).

Model found on zero-team history (research/sim_realised/README.md):
    spread_h = A*short + B*(P(S, D + short) - P(S, D)) + c        (hourly R2 0.951 vs 0.930 linear)
with short = load_err - renew_err - 0.5*thermal_err (MW). Ex ante the short is unknown; E over N(mu, sigma^2).
"""
from __future__ import annotations
import glob
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent / "out"
A, B = 0.0155, 0.48          # fitted on 2023-2024 hourly (2023: 0.0154/0.46, 2024: 0.0155/0.51)
K_LIN = 0.0196               # linear-only slope (what Ŝ implicitly uses)
GH_X, GH_W = np.polynomial.hermite_e.hermegauss(9)
GH_W = GH_W / GH_W.sum()


def clear_price(p: np.ndarray, s: np.ndarray, d: np.ndarray) -> float:
    i = int(np.argmax(s >= d))
    return float(p[i])


def expected_move(p, s, d, mu: float, sigma: float) -> float:
    """E[P(S, D+x) - P(S, D)] for x ~ N(mu, sigma^2) (9-point Gauss-Hermite)."""
    p0 = clear_price(p, s, d)
    return float(sum(w * (clear_price(p, s, d + mu + sigma * x) - p0) for x, w in zip(GH_X, GH_W)))


def candidate_shat(s_base: float, move: float, mu_move0: float = 0.0) -> float:
    """Ŝ' = Ŝ re-mapped: linear share A/K_LIN of Ŝ + B * expected curve move."""
    return s_base * (A / K_LIN) + B * (move - mu_move0)


def load_curves(hist: Path) -> dict:
    out = {}
    for fn in sorted(glob.glob(str(hist / "day_ahead_curves/*.parquet"))):
        c = pd.read_parquet(fn)
        for t, cc in c.groupby("delivery_utc"):
            out[t] = (cc.price_eur_mwh.to_numpy(), cc.cumulative_supply_mw.to_numpy(), cc.cumulative_demand_mw.to_numpy())
    return out
