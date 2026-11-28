"""Reference distribution for the live kill switch, from bot/_v2_backtest.py daily CSVs (read-only).

  SF_V2_EXTRAS=0 uv run python bot/_v2_backtest.py --strategy bot.strategy_v2:decide bot.strategy_v0:decide \
      --limit-mw 20 --max-orders 1 --csv-dir /tmp/sfbt          # same for 60 and 180
  uv run python research/scripts/live_monitor/build_ref.py --csv-dir /tmp/sfbt

Writes research/scripts/live_monitor/ref.json: per limit (20/60/180 MW) the daily PnL mean/sd of v2 and v0 over the
reference window, the calibrated z threshold and its false-alarm / detection rates (see research/live_monitor.md).
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
# Rounds per exposure regime tonight: 20 MW 20:33-00:00 CET at 60 s, 60 MW 00-04 at 30 s, 180 MW 04-08 at 20 s.
LIMITS = {20: 210, 60: 480, 180: 720}
WIN, MIN_ROUNDS = 20, 10  # rolling window, rounds before the PnL rule may fire
TARGET_FA, WATCH_FA = 0.05, 0.25  # false alarm per whole regime for ROLLBACK / WATCH
N_BOOT, BLOCK = 2000, 10  # circular block bootstrap of backtest days (keeps runs of bad days together)


def zpath(x: np.ndarray, mu: float, sd: float) -> np.ndarray:
    """z of the last min(k, WIN) rounds after each round k along the last axis (nan before MIN_ROUNDS)."""
    c = np.concatenate([np.zeros(x.shape[:-1] + (1,)), np.cumsum(x - mu, axis=-1)], axis=-1)
    k = np.arange(1, x.shape[-1] + 1)
    m = np.minimum(k, WIN)
    z = (c[..., k] - c[..., k - m]) / (sd * np.sqrt(m))
    z[..., k < MIN_ROUNDS] = np.nan
    return z


def fires(x, mu, sd, zc, v0_mu) -> np.ndarray:
    """Per round: PnL rule fires (z < zc and window mean below v0's expected day)."""
    c = np.concatenate([np.zeros(x.shape[:-1] + (1,)), np.cumsum(x, axis=-1)], axis=-1)
    k = np.arange(1, x.shape[-1] + 1)
    m = np.minimum(k, WIN)
    mean = (c[..., k] - c[..., k - m]) / m
    return (zpath(x, mu, sd) < zc) & (mean < v0_mu)


def boot(x: np.ndarray, length: int, seed: int = 0) -> np.ndarray:
    """N_BOOT paths of `length` rounds built from random BLOCK-day runs of x (circular)."""
    rng = np.random.default_rng(seed)
    nb = -(-length // BLOCK)
    starts = rng.integers(0, len(x), (N_BOOT, nb))
    idx = (starts[..., None] + np.arange(BLOCK)).reshape(N_BOOT, -1)[:, :length] % len(x)
    return x[idx]


def rate(paths, mu, sd, zc, v0_mu) -> float:
    return float(fires(paths, mu, sd, zc, v0_mu).any(axis=-1).mean())


def calibrate(paths, mu, sd, v0_mu, target) -> float:
    for cand in np.arange(-1.0, -6.01, -0.05):  # least strict threshold meeting the false-alarm target
        if rate(paths, mu, sd, cand, v0_mu) <= target:
            return round(float(cand), 2)
    return -6.0


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv-dir", type=Path, default=Path("/tmp/sfbt"))
    a = ap.parse_args()
    out = {"win": WIN, "min_rounds": MIN_ROUNDS, "target_fa": TARGET_FA, "watch_fa": WATCH_FA,
           "block": BLOCK, "n_boot": N_BOOT, "limits": {}}
    for lim, length in LIMITS.items():
        f2 = a.csv_dir / f"bot.strategy_v2_decide_{lim}_1.csv"
        f0 = a.csv_dir / f"bot.strategy_v0_decide_{lim}_1.csv"
        if not f2.exists():
            continue
        d2 = pd.read_csv(f2)  # whole walk-forward 2023-07..2024-12: one bad month must not set the threshold alone
        d0 = pd.read_csv(f0) if f0.exists() else None
        x = d2["pnl"].to_numpy()
        mu, sd = float(x.mean()), float(x.std(ddof=1))
        v0_mu = float(d0["pnl"].mean()) if d0 is not None else 0.0
        P = boot(x, length)
        zc = calibrate(P, mu, sd, v0_mu, TARGET_FA)
        wz = calibrate(P, mu, sd, np.inf, WATCH_FA)
        short = boot(x, 40, seed=1)
        dead, flip = short - mu + v0_mu, short - 2 * mu  # edge collapsed to v0's mean / v2 trading the wrong way
        roll = pd.Series(x).rolling(WIN).sum().dropna()
        traded = d2["traded_hours"].clip(lower=1)
        out["limits"][str(lim)] = {
            "regime_rounds": length, "days": len(x),
            "v2_mu": round(mu, 1), "v2_sd": round(sd, 1), "v2_mu_90d": round(float(x[-90:].mean()), 1),
            "v0_mu": round(v0_mu, 1), "v0_sd": round(float(d0["pnl"].std(ddof=1)), 1) if d0 is not None else None,
            "v2_p01": round(float(np.quantile(x, 0.01)), 1), "v2_p05": round(float(np.quantile(x, 0.05)), 1),
            "v2_win_days": round(float((x > 0).mean()), 3),
            "v2_mwh_per_traded_hour": round(float((d2["filled_mwh"] / traded).mean()), 2),
            "v2_traded_hours_mean": round(float(d2["traded_hours"].mean()), 2),
            "v2_err_days": int((d2["error"].notna() & (d2["error"].astype(str) != "")).sum()),
            "z_crit": zc, "fa_regime": round(rate(P, mu, sd, zc, v0_mu), 3),
            "fa_per_check": round(float(fires(P, mu, sd, zc, v0_mu)[:, MIN_ROUNDS:].mean()), 5),
            "fa_hist_150": round(rate(np.lib.stride_tricks.sliding_window_view(np.r_[x, x[:150]], 150)[:len(x)],
                                      mu, sd, zc, v0_mu), 3),
            "detect_dead_20": round(rate(dead[:, :20], mu, sd, zc, v0_mu), 3),
            "detect_dead_40": round(rate(dead, mu, sd, zc, v0_mu), 3),
            "detect_flip_20": round(rate(flip[:, :20], mu, sd, zc, v0_mu), 3),
            "detect_flip_40": round(rate(flip, mu, sd, zc, v0_mu), 3),
            "win_sum_p01": round(float(roll.quantile(0.01))), "win_sum_p05": round(float(roll.quantile(0.05))),
            "watch_z": wz, "fa_watch_regime": round(rate(P, mu, sd, wz, np.inf), 3),
        }
    (HERE / "ref.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
