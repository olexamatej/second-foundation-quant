"""Build seasonal-prior variants of the recorded v2rb walk-forward signal for research/sizing/evaluate.py.

Input: runs/research/sizing/v2rb/rec_*.parquet (550 days 2023-07..2024-12; s_hat = Ŝ_v2r + drift, d_hat, shift =
v2rd bias, drift) and the archive's hourly e_load = (actual − DA view) load / 1000 (runs/research/season_prior/hist.parquet,
built from bot/_v2_core.history_frame()).

Per day D (all fits on rows of days ≤ D−2):
  prior   = research/season_prior/prior.load_prior (c_L from the structural lstsq of spread on [1, E] as _v2_core.fitted)
  drift'  = drift − KD·EWMA_hl10(daily mean prior on the drift's residual days)   (v2rb's drift recomputed against
            Ŝ_v2r + prior: EWMA is linear and the recorded drift never hits its ±15 cap, so this is exact up to the
            residual-day set, which is taken from the recorded days in [D−121, D−2])
  s_hat'  = Ŝ_v2r + prior + drift'
  d_hat'  = d_hat + da_shape (variants with _da)

  nice -n 19 .venv/bin/python research/season_prior/build.py
"""
from __future__ import annotations

import glob
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from research.season_prior import prior as P  # noqa: E402

OUT = ROOT / "runs/research/season_prior"
KD, HL, CAP, MIN_D = 0.5, 10.0, 15.0, 5  # strategy_v2rb drift constants


def c_load_series(days: list[pd.Timestamp]) -> dict:
    """Spread EUR per GW of load imbalance, structural lstsq on rows < D−1 (as _v2_core.fitted's c[3])."""
    from bot import _v2_core as core
    a = core.training_arrays()
    out = {}
    for d in days:
        tr = a["t"] < (d - pd.Timedelta(days=1)).value
        E = a["E"][tr]
        c, *_ = np.linalg.lstsq(np.column_stack([np.ones(len(E)), E]), a["s"][tr], rcond=None)
        out[d] = float(c[3])
    return out


def drift_adj(prior_day: pd.Series, day: pd.Timestamp, rec_days: pd.DatetimeIndex) -> float:
    """KD · EWMA of the prior's daily mean over the drift's residual days (recorded days in [D−121, D−2])."""
    last = day - pd.Timedelta(days=1)
    m = (rec_days < last) & (rec_days >= last - pd.Timedelta(days=120))
    ds = rec_days[m]
    if len(ds) < MIN_D:
        return 0.0
    w = 0.5 ** (((day - ds) / pd.Timedelta(days=1)).to_numpy(float) / HL)
    return KD * float(np.sum(w * prior_day.reindex(ds).to_numpy()) / np.sum(w))


def build(rec: pd.DataFrame, hist: pd.DataFrame, c_load: dict, K: int, phase: float = 0.0, hourly: bool = False,
          scale: float = 1.0, adjust_drift: bool = True, da: bool = False, frozen: tuple | None = None) -> pd.DataFrame:
    """phase: the fitted curve is evaluated at doy + phase (fit at phase 0). frozen=(lo, hi): fit once on hist days in [lo, hi) and apply everywhere (overfit check, not gate-legal)."""
    rec = rec.copy()
    t_all = pd.DatetimeIndex(rec["delivery_utc"])
    rec_days = pd.DatetimeIndex(sorted(t_all.floor("D").unique()))
    s_v2r = rec["s_hat"].to_numpy() - rec["drift"].to_numpy()
    new_s, new_d = rec["s_hat"].to_numpy().copy(), rec["d_hat"].to_numpy().copy()
    if frozen is not None:
        lo, hi = (pd.Timestamp(x, tz="UTC") for x in frozen)
        hf = hist[(hist.index >= lo) & (hist.index < hi)]
        hf = hf[np.isfinite(hf["e_load"].to_numpy())]
        g = hf["e_load"].groupby(hf.index.floor("D")).mean()
        coef_f = P.fit_daily(pd.DatetimeIndex(g.index), g.to_numpy(), K)
    # DA residual (limits) on recorded rows
    da_res = None
    if da:
        px = hist["da"].reindex(t_all).to_numpy()
        da_res = pd.Series(px - rec["d_hat"].to_numpy() - rec["shift"].to_numpy(), index=t_all)
    for day in rec_days:
        m = (t_all.floor("D") == day)
        t = t_all[m]
        cl = scale * c_load[day]
        if frozen is not None:
            f = lambda tt: cl * P.apply_daily(coef_f, tt, phase)  # noqa: E731
        else:
            hp = hist[hist.index < day - pd.Timedelta(days=1)]
            hp = hp[np.isfinite(hp["e_load"].to_numpy())]
            if hp.index.floor("D").nunique() < P.MIN_DAYS:
                f = lambda tt: np.zeros(len(tt))  # noqa: E731
            elif hourly:
                coef = P.fit_hourly(hp.index, hp["e_load"].to_numpy(), K)
                f = lambda tt, coef=coef: cl * P.apply_hourly(coef, tt, phase)  # noqa: E731
            else:
                g = hp["e_load"].groupby(hp.index.floor("D")).mean()
                coef = P.fit_daily(pd.DatetimeIndex(g.index), g.to_numpy(), K)
                f = lambda tt, coef=coef: cl * P.apply_daily(coef, tt, phase)  # noqa: E731
        pr = f(t)
        dr = rec["drift"].to_numpy()[m][0]
        if adjust_drift:
            past = rec_days[(rec_days < day - pd.Timedelta(days=1)) & (rec_days >= day - pd.Timedelta(days=121))]
            if len(past):
                pt = pd.DatetimeIndex(np.concatenate([past + pd.Timedelta(hours=h) for h in range(24)]))
                pd_day = pd.Series(f(pt), index=pt).groupby(pt.floor("D")).mean()
                dr = float(np.clip(dr - drift_adj(pd_day, day, rec_days), -CAP, CAP))
        new_s[m] = s_v2r[m] + pr + dr
        if da:
            r = da_res[da_res.index < day - pd.Timedelta(days=1)].dropna()
            if r.index.floor("D").nunique() >= P.MIN_DAYS:
                coef = P.fit_hourly(pd.DatetimeIndex(r.index), r.to_numpy(), 1)
                new_d[m] = new_d[m] + P.apply_hourly(coef, t)
    rec["s_hat"], rec["d_hat"] = new_s, new_d
    return rec


VARIANTS = {
    "base": None,
    "L1": dict(K=1),
    "L2": dict(K=2),
    "L1h": dict(K=1, hourly=True),
    "L2_da": dict(K=2, da=True),
    "L1_da": dict(K=1, da=True),
    "L2_nodr": dict(K=2, adjust_drift=False),
    "L2_s0.5": dict(K=2, scale=0.5),
    "L2_p-30": dict(K=2, phase=-30), "L2_p-15": dict(K=2, phase=-15),
    "L2_p+15": dict(K=2, phase=15), "L2_p+30": dict(K=2, phase=30),
    "L2_fit23": dict(K=2, frozen=("2023-01-01", "2024-01-01")),  # fit 2023 → apply all (test 2024)
    "L2_fit24": dict(K=2, frozen=("2024-01-01", "2025-01-01")),  # fit 2024 → apply all (test 2023, look-ahead)
    "L1_fit23": dict(K=1, frozen=("2023-01-01", "2024-01-01")),
    "L1_fit24": dict(K=1, frozen=("2024-01-01", "2025-01-01")),
}


def main() -> None:
    want = sys.argv[1:] or list(VARIANTS)
    rec = pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(str(ROOT / "runs/research/sizing/v2rb/rec_*.parquet")))])
    rec = rec.drop_duplicates("delivery_utc").sort_values("delivery_utc", ignore_index=True)
    hist = pd.read_parquet(OUT / "hist.parquet").set_index("delivery_utc")
    days = sorted(pd.DatetimeIndex(rec["delivery_utc"]).floor("D").unique())
    c_load = c_load_series(days)
    print("c_load range", min(c_load.values()), max(c_load.values()))
    for v in want:
        out = rec if VARIANTS[v] is None else build(rec, hist, c_load, **VARIANTS[v])
        d = (out["s_hat"] - rec["s_hat"])
        print(v, "Δŝ mean %.2f sd %.2f | Δd sd %.2f" % (d.mean(), d.std(), (out["d_hat"] - rec["d_hat"]).std()), flush=True)
        (OUT / "rec").mkdir(parents=True, exist_ok=True)
        out.to_parquet(OUT / "rec" / f"{v}.parquet")


if __name__ == "__main__":
    main()
