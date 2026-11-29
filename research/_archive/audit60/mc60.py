"""P(1.) re-computed from live 60 MW reality (audit60).

A) empirical: 5-day block bootstrap of all 21 teams' observed 60 MW daily PnL (same days for everyone, so the
   cross-team correlation is kept). Remaining 60 MW rounds at x1, then 720 rounds at 180 MW (x3 = same per-MW).
   Our daily PnL gets a shift delta EUR/MW/day (what-if: we fix part of the deficit). Start = current overall totals.
B) crowd_sim/mc.py with real inputs: same sim runs and paths, but G0 = live gap to the leader and live/hist ratios
   from 60 MW (us live/hist v2rs@60, leader live / Mixstars-proxy hist@60, same months Jul-Aug).

  uv run python -I research/audit60/mc60.py research/audit60/data/td research/audit60/data/teams.json R60
"""
from __future__ import annotations

import glob
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
NP, BLK = 4000, 5


def load_days(prefix: str) -> tuple[list[str], np.ndarray, list[str]]:
    P: dict[str, dict[str, float]] = {}
    days = []
    for f in sorted(glob.glob(prefix + "_*.json")):
        d = json.load(open(f))
        if not d.get("complete"):
            continue
        days.append(d["day"])
        for t in d["teams"]:
            P.setdefault(t["team_name"], {})[d["day"]] = t["pnl_eur"]
        P.setdefault("bahnaci.cz", {})[d["day"]] = d["our_team"]["pnl_eur"]
    names = sorted(P)
    return names, np.array([[P[n].get(x, 0.0) for x in days] for n in names]), days


def boot(X: np.ndarray, n: int, rng, world: np.ndarray | None = None) -> np.ndarray:
    """(NP, teams) sums of n bootstrapped days (5-day blocks, common across teams).
    world: optional (NP, k) per-path block starts = a resampled 'true' world (parameter uncertainty)."""
    T = X.shape[1]
    out = np.zeros((NP, X.shape[0]))
    for j in range(0, n, BLK):
        st = rng.integers(0, T - BLK + 1, NP) if world is None else world[np.arange(NP), rng.integers(0, world.shape[1], NP)]
        for b in range(min(BLK, n - j)):
            out += X[:, st + b].T
    return out


def part_a(names, X, start, r60):
    us = names.index("bahnaci.cz")
    rng = np.random.default_rng(7)
    S60, S180 = boot(X, r60, rng), boot(X, 720, rng) * 3.0
    base = start[None, :] + S60 + S180
    print(f"A) bootstrap {X.shape[1]} live 60 MW days, R60={r60} more 60 MW rounds + 720 @180 (x3)")
    for delta in (0, 50, 100, 150, 165, 200):
        tot = base.copy()
        tot[:, us] += delta * (60 * r60 + 180 * 720)
        p1 = float((tot.argmax(1) == us).mean())
        rank = (tot > tot[:, [us]]).sum(1) + 1
        print(f"  delta {delta:+4d} EUR/MW/d: P(1.) {p1:.3f}  median rank {np.median(rank):.0f}  P(top3) {(rank<=3).mean():.3f}")
    # same, but 180 MW phase only (as crowd_sim assumes): start gap as now, no more 60 MW rounds
    tot = start[None, :] + S180
    print(f"  (180 only, no further 60 MW rounds, delta 0) P(1.) {float((tot.argmax(1) == us).mean()):.3f}")
    # parameter uncertainty: each path first resamples its own 'true world' of 39 days (8 blocks)
    W = rng.integers(0, X.shape[1] - BLK + 1, (NP, X.shape[1] // BLK))
    tot = start[None, :] + boot(X, r60, rng, W) + boot(X, 720, rng, W) * 3.0
    for delta in (0, 50, 100):
        t2 = tot.copy(); t2[:, us] += delta * (60 * r60 + 180 * 720)
        print(f"  with parameter uncertainty, delta {delta:+d}: P(1.) {float((t2.argmax(1) == us).mean()):.3f}")


def part_b(gap: float, r_us: float, r_mx: float):
    sys.path.insert(0, str(ROOT / "research/crowd_sim"))
    import mc as cmc  # read-only reuse of crowd_sim's loader and path sampler

    R = cmc.load()
    days = next(iter(R.values())).index
    idx = cmc.paths(days, np.random.default_rng(11))
    print(f"B) crowd_sim/mc.py worlds with G0={gap/1e3:.0f}k, us x{r_us:.2f}, rival(Mixstars-proxy slot) x{r_mx:.2f}")
    print("   (original: G0 0, us x0.95, Mixstars x1.24)")
    for key in [("base", 0, "full", 0.0), ("base", 0, "full", 0.0075), ("base", 3, "full", 0.0), ("base", 5, "full", 0.0075),
                ("base", 10, "full", 0.015)]:
        if key not in R:
            continue
        d = R[key]
        us = d["us"].reindex(days).fillna(0).values[idx].sum(1)
        mx = d["mix"].reindex(days).fillna(0).values[idx].sum(1)
        p_orig = float((0.95 * us - 1.24 * mx > 0).mean())
        p_new = float((gap + r_us * us - r_mx * mx > 0).mean())
        print(f"   {key}: P(1.) orig {p_orig:.2f} -> real inputs {p_new:.2f}")


def main() -> None:
    prefix, teams_json, r60 = sys.argv[1], sys.argv[2], int(sys.argv[3])
    names, X, days = load_days(prefix)
    T = json.load(open(teams_json))
    tot = {t["team_name"]: t["overall_pnl_eur"] for t in T["teams"]}
    start = np.array([tot.get(n, 0.0) for n in names])
    lead = max(tot.values())
    print(f"start: us {tot['bahnaci.cz']/1e3:.0f}k, leader {lead/1e3:.0f}k, gap {(tot['bahnaci.cz']-lead)/1e3:.0f}k; live days {days[0]}..{days[-1]}")
    part_a(names, X, start, r60)
    us = X[names.index("bahnaci.cz")].mean() / 60
    ld = X[names.index("aLLMighty aLLMonds")].mean() / 60
    # hist @60, fam d, Jul-Aug 2023/24 (rival_proxy/out/monthly.md): v2rs 1904k / 124 d, Mixstars 1240k / 124 d
    h_us, h_mx = 1904e3 / 124 / 60, 1240e3 / 124 / 60
    part_b(tot["bahnaci.cz"] - lead, us / h_us, ld / h_mx)


if __name__ == "__main__":
    main()
