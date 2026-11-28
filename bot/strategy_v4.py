"""Strategy v4: v2 + the pieces that passed their own gate, each behind an env switch (all off = strategy_v2).

  SF_V4_BASE=v2|v3|v2r  source of Ŝ, D̂: strategy_v2.predict (default), v3's calendar model (strategy_v3.predict;
                    SF_V4_WEEKDAY=1 is an alias for v3) or v2 + lag-1 overlay (strategy_v2r.predict)
  SF_V4_CONF=1      confidence sizing (bot/_v3_conf.py): s_eff = b_h·Ŝ per UTC hour, b_h and σ_h from the model's
                    walk-forward OOS residuals of hours ended by the gate (SF_V4_CONF_RULE, default shrink;
                    table source SF_V4_CONF_PRED, default runs/research/v4/pred_<base>.parquet)
  SF_V4_CROWD=1     crowd correction (bot/_v3_crowd.py): s_eff −= K_crowd·F̂, F̂ = others' net flow profile from
                    finished live rounds ≤ D−2 (SF_V4_CROWD_FILE, default the live_impact cache live_hours.csv)
  SF_V4_K=<float>   realised impact per MW used for sizing and ladder prices (default 0.0195 = v2)
  SF_V4_BETA=<float> ladder slope dE[spread]/dDA (default 1.0 = v2)

Order of operations per product: Ŝ → crowd shift → confidence shrink → q = min(limit, |s_eff|/(2K)) →
v2's ladder with (K, β). Any exception → strategy_v2.decide. Never calls bot.strategy; if v2's fallback chain
re-enters this module (bot.strategy pointing here), the re-entry goes to v0, as in v3.
Env is read per call, so one process can run several configurations (`decide_with`).
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from bot import _v2_core as core
from bot import strategy_v2 as v2

ROOT = Path(__file__).resolve().parents[1]
K_V2 = 0.0195
CROWD_FILE = ROOT / "research" / "scripts" / "live_impact" / "cache" / "live_hours.csv"
CROWD_BASE_LIMIT = 20.0  # per-product limit of the rounds in live_hours.csv when it has no limit column


@dataclass(frozen=True)
class Config:
    base: str = "v2"
    conf: bool = False
    crowd: bool = False
    k: float = K_V2
    beta: float = 1.0
    conf_rule: str = "shrink"
    conf_window_d: int = 120
    conf_pred: str = ""
    crowd_file: str = str(CROWD_FILE)

    @property
    def is_v2(self) -> bool:
        return self.base == "v2" and not (self.conf or self.crowd) and self.k == K_V2 and self.beta == 1.0


BASES = ("v2", "v3", "v2r")


def config_from_env(env=os.environ) -> Config:
    on = lambda k: env.get(k, "0") not in ("", "0")  # noqa: E731
    base = env.get("SF_V4_BASE") or ("v3" if on("SF_V4_WEEKDAY") else "v2")
    if base not in BASES:
        raise ValueError(f"SF_V4_BASE {base!r} not in {BASES}")
    return Config(base=base, conf=on("SF_V4_CONF"), crowd=on("SF_V4_CROWD"),
                  k=float(env.get("SF_V4_K") or K_V2), beta=float(env.get("SF_V4_BETA") or 1.0),
                  conf_rule=env.get("SF_V4_CONF_RULE", "shrink"),
                  conf_window_d=int(env.get("SF_V4_CONF_WINDOW", "120")),
                  conf_pred=env.get("SF_V4_CONF_PRED", ""), crowd_file=env.get("SF_V4_CROWD_FILE", str(CROWD_FILE)))


# ---------- pure pieces ----------

def ladder(s: float, d: float, q: float, n: int, lo: float, hi: float, k: float, beta: float
           ) -> list[tuple[str, float, float]]:
    """strategy_v2.ladder with the total q, K and β explicit (same arithmetic, so K=0.0195, β=1 gives v2's book)."""
    if not (np.isfinite(s) and np.isfinite(d) and np.isfinite(q)) or s == 0 or q <= 0:
        return []
    sgn = 1.0 if s > 0 else -1.0
    m = max(1, min(n, int(q // v2.MIN_TRANCHE_MW)))
    vol = np.floor(q / m * 1000) / 1000
    if vol <= 0:
        return []
    side = "buy" if sgn > 0 else "sell"
    out = []
    for i in range(1, m + 1):
        p = d + sgn * (abs(s) - 2 * k * (i - 0.5) * q / m) / beta
        out.append((side, round(float(min(hi, max(lo, p))), 2), float(vol)))
    return out


def book(products, s_hat, d_hat, s_eff, lim: dict[str, Any], k: float, beta: float) -> list[dict[str, Any]]:
    """Orders for one day. Side and per-side limit follow the raw Ŝ as in v2; size and prices follow s_eff."""
    lo, hi = lim["price_floor_eur_mwh"], lim["price_cap_eur_mwh"]
    n = int(lim.get("max_orders_per_side_per_product") or 1)
    orders = []
    for product, s0, d, s in zip(products, s_hat, d_hat, s_eff):
        if np.sign(s) != np.sign(s0):  # a correction that flips the side: no trade rather than the other side's cap
            continue
        side = "buy" if s0 > 0 else "sell"
        cap = float(lim.get(f"max_{side}_mw_per_product") or 0.0)
        q = min(cap, abs(s) / (2 * k))
        for sd, price, vol in ladder(float(s), float(d), q, n, lo, hi, k, beta):
            orders.append({"delivery_utc": product, "side": sd, "price_eur_mwh": price, "volume_mw": vol})
    return orders


# ---------- inputs ----------

def predict(brief: dict[str, Any], spreads: pd.DataFrame, base: str) -> pd.DataFrame | None:
    """delivery_utc, s_hat, d_hat from the base model's predict (same frame contract for v2, v3, v2r)."""
    if base == "v2":
        return v2.predict(brief, spreads)
    if base == "v3":
        from bot import strategy_v3

        return strategy_v3.predict(brief, spreads)
    if base == "v2r":
        from bot import strategy_v2r

        return strategy_v2r.predict(brief, spreads)
    raise ValueError(f"unknown base {base!r}")


@lru_cache(maxsize=4)
def _conf_resid(path: str) -> pd.DataFrame:
    r = pd.read_parquet(path, columns=["delivery_utc", "s_hat", "spread"])
    r["delivery_utc"] = pd.to_datetime(r["delivery_utc"], utc=True)
    return r


def conf_slopes(cfg: Config, gate: pd.Timestamp, hours: np.ndarray) -> np.ndarray:
    from bot import _v3_conf as conf

    path = cfg.conf_pred or str(ROOT / "runs" / "research" / "v4" / f"pred_{cfg.base}.parquet")
    tab = conf.conf_table(_conf_resid(path), gate, cfg.conf_window_d)
    s_one, _ = conf.size(np.ones(len(hours)), hours, tab, np.inf, rule="shrink")
    if cfg.conf_rule != "shrink":
        raise ValueError(f"SF_V4_CONF_RULE {cfg.conf_rule!r} not supported")  # mv/skip did not pass gate
    return s_one  # = b_h


@lru_cache(maxsize=4)
def _crowd_past(path: str, mtime: float) -> pd.DataFrame:
    from bot import _v3_crowd as crowd

    lh = pd.read_csv(path, parse_dates=["delivery_start"])
    t = pd.to_datetime(lh["delivery_start"], utc=True)
    lim = lh["limit_mw"] if "limit_mw" in lh.columns else CROWD_BASE_LIMIT
    return pd.DataFrame({"day": t.dt.tz_localize(None).dt.normalize(), "hour": t.dt.hour,
                         "others_mw": crowd.others_flow(lh["team_net"], lh["own_net"]).to_numpy(), "limit_mw": lim})


def crowd_flow(cfg: Config, products, limit_mw: float) -> np.ndarray:
    from bot import _v3_crowd as crowd

    t = pd.to_datetime(pd.Series(products), utc=True)
    past = _crowd_past(cfg.crowd_file, os.path.getmtime(cfg.crowd_file))
    prof = crowd.flow_profile(past, t.iloc[0].tz_localize(None).normalize(), limit_mw)
    return prof.reindex(t.dt.hour.to_numpy()).to_numpy(float)


# ---------- entry ----------

def decide_with(cfg: Config, brief: dict[str, Any], spreads: pd.DataFrame) -> list[dict[str, Any]]:
    """v4 book for a given config; raises on any failure (decide() turns that into the v2 fallback)."""
    pred = predict(brief, spreads, cfg.base)
    if pred is None:
        raise ValueError("no v4 prediction")
    lim = brief["order_constraints"]
    s_hat, d_hat = pred["s_hat"].to_numpy(float), pred["d_hat"].to_numpy(float)
    s_eff = s_hat.copy()
    if cfg.crowd:
        from bot import _v3_crowd as crowd

        limit = float(lim.get("max_buy_mw_per_product") or 0.0)
        s_eff = crowd.adjust_spread(s_eff, crowd_flow(cfg, brief["products"], limit))
    if cfg.conf:
        hours = pd.to_datetime(pred["delivery_utc"], utc=True).dt.hour.to_numpy()
        s_eff = conf_slopes(cfg, v2._gate(brief), hours) * s_eff
    if not np.isfinite(s_eff).all():
        raise ValueError("v4 s_eff not finite")
    return book(brief["products"], s_hat, d_hat, s_eff, lim, cfg.k, cfg.beta)


_active = False


def decide(brief: dict[str, Any], spreads: pd.DataFrame) -> list[dict[str, Any]]:
    global _active
    if _active:  # v2 → v1 → bot.strategy → (this module): stop at v0 instead of looping (pitfall R1)
        from bot import strategy_v0

        return strategy_v0.decide(brief, spreads)
    try:
        cfg = config_from_env()
        if not cfg.is_v2:
            return decide_with(cfg, brief, spreads)
    except Exception:  # noqa: BLE001 — any v4 failure (bad env included): v2 decides
        pass
    _active = True
    try:
        return v2.decide(brief, spreads)
    finally:
        _active = False
