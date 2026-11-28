"""v2rb core: level-drift correction of Ŝ from v2r's own recent daily mean residual (research/drift_fix).

v2's fit is frozen for live days (cutoff = t_end), and live outturns drifted from the archive (wind prior), so
Ŝ_v2r runs biased. The correction is a plain additive Ŝ shift, composable with any other Ŝ adjustment:

    shift(D) = clip(k · EWMA_hl{ mean_h(spread − Ŝ_v2r) over settled days ≤ D−2 }, ±CAP)

Daily residuals use only days with ≥ MIN_HOURS hours that have both a realised spread and a stored Ŝ_v2r, so the
function is leak-free whenever `spreads` is gate-masked (D−1 is never used, settled or not). Fewer than MIN_DAYS
residual days → None (caller keeps exact v2r).

Ŝ_v2r store: delivery hour → Ŝ_v2r, kept in this module (bot/run.py reloads only bot.strategy, so it survives
rounds). Seeded from research/drift_fix/shat_v2r_live.parquet (offline replay of live days with the same frozen
model, no feeds), then every live decide records its own Ŝ_v2r (live value wins).
"""

from __future__ import annotations

import json
import os
import sys
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SEED = ROOT / "research" / "drift_fix" / "shat_v2r_live.parquet"
MIN_HOURS = 20
_live: dict[pd.Timestamp, float] = {}
_loaded = False


def live_file() -> Path | None:
    """runs/live/v2rb_shat.jsonl only inside the live bot (main script bot/run.py) or via env SF_V2RB_SHAT."""
    if os.environ.get("SF_V2RB_SHAT"):
        return Path(os.environ["SF_V2RB_SHAT"])
    main = Path(getattr(sys.modules.get("__main__"), "__file__", "") or "x").resolve()
    return ROOT / "runs/live/v2rb_shat.jsonl" if main == ROOT / "bot" / "run.py" else None


def _load() -> None:
    """Restore recorded live Ŝ_v2r after a restart (last row per hour wins; bad rows skipped)."""
    global _loaded
    _loaded = True
    path = live_file()
    if path is None or not path.exists():
        return
    try:
        lines = path.read_text().splitlines()
    except Exception:
        return
    for line in lines:
        try:
            r = json.loads(line)
            v = float(r["s_hat"])
            if np.isfinite(v):
                _live[pd.Timestamp(r["delivery_utc"]).tz_convert("UTC")] = v
        except Exception:
            continue


@lru_cache(maxsize=1)
def _seed() -> pd.Series:
    try:
        s = pd.read_parquet(SEED)
        return pd.Series(s["s_hat"].to_numpy(float), index=pd.DatetimeIndex(pd.to_datetime(s["delivery_utc"], utc=True)))
    except Exception:
        return pd.Series(dtype=float, index=pd.DatetimeIndex([], tz="UTC"))


def record(delivery_utc, s_hat) -> None:
    if not _loaded:
        _load()
    rows = []
    for t, v in zip(pd.to_datetime(pd.Series(delivery_utc), utc=True), np.asarray(s_hat, float)):
        if np.isfinite(v):
            _live[t] = float(v)
            rows.append(json.dumps({"delivery_utc": t.isoformat(), "s_hat": float(v)}))
    path = live_file()
    if path is not None and rows:
        try:
            with path.open("a") as f:
                f.write("\n".join(rows) + "\n")
        except Exception:
            pass  # persistence never affects the book


def store() -> pd.Series:
    if not _loaded:
        _load()
    seed = _seed()
    if not _live:
        return seed
    live = pd.Series(_live)
    return pd.concat([seed[~seed.index.isin(live.index)], live]).sort_index()


def daily_residuals(spreads: pd.DataFrame, shat: pd.Series, day: pd.Timestamp) -> pd.Series:
    """Mean(spread − Ŝ) per settled day ≤ day−2 with ≥ MIN_HOURS matched hours, index = day (UTC midnight)."""
    sp = spreads.dropna(subset=["spread"])
    t = pd.DatetimeIndex(pd.to_datetime(sp["delivery_utc"], utc=True))
    last = day - pd.Timedelta(days=1)  # exclusive: days < D−1
    s = pd.Series(sp["spread"].to_numpy(float), index=t)
    s = s[(s.index < last) & (s.index >= last - pd.Timedelta(days=120))]
    s = s[~s.index.duplicated(keep="last")]
    r = (s - shat.reindex(s.index)).dropna()
    g = r.groupby(r.index.floor("D")).agg(["mean", "count"])
    return g.loc[g["count"] >= MIN_HOURS, "mean"]


def shift(spreads: pd.DataFrame, shat: pd.Series, day: pd.Timestamp, k: float, half_life: float,
          min_days: int, cap: float) -> float | None:
    """Additive Ŝ shift for delivery day `day`; None when the residual history is too short."""
    if k == 0:
        return 0.0
    r = daily_residuals(spreads, shat, day)
    if len(r) < min_days:
        return None
    age = ((day - r.index) / pd.Timedelta(days=1)).to_numpy(float)
    w = 0.5 ** (age / half_life)
    return float(np.clip(k * np.sum(w * r.to_numpy()) / np.sum(w), -cap, cap))
