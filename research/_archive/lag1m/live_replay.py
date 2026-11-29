"""Live replay of v2rm candidates (A: extra lag-1 term, C: aggressive limits on big |am|) vs v2rb. Read-only; no API.

Window 1 (01-05..02-12, outlooks cached): Ŝ_v2r and D̂ recomputed per day as research/drift_fix/live_replay.py
(frozen live model, no feeds); v2rb = Ŝ_v2r + drift shift (k 0.5, hl 10), limits D̂ + v2rd bias.
Window 2 (02-13..last live day, no outlook cache): Ŝ reconstructed from the live book (side, MW, n = 1):
unsaturated hours |Ŝ| = 2K·mw exactly, saturated hours |Ŝ| = median saturated |Ŝ_v2rb| of window 1; the live
limit is kept as the base limit (it already embeds whatever D̂/bias the live bot used). APPROXIMATE.

Fill iff limit crosses live DA (aggressive always fills, DA impact of our own volume ignored);
PnL = net·(realised₀ − K·net − DA), realised₀ = live realised + K·(our live net).

  nice -n 19 .venv/bin/python research/lag1m/live_replay.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "research" / "lag1m"))

from bot import _v2r_core as core_r  # noqa: E402
from bot import _v2rb_core as cb  # noqa: E402
from bot import strategy_v2 as v2  # noqa: E402
from bot import strategy_v2rd as v2rd  # noqa: E402
import importlib.util  # noqa: E402

_spec = importlib.util.spec_from_file_location("drift_live_replay", ROOT / "research/drift_fix/live_replay.py")
dl = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(dl)
from hist_bt import AGG, AGG_T, increments  # noqa: E402

K = v2.K_REAL
OUT = Path(__file__).parent / "out"
LIMITS = (20.0, 60.0, 180.0)


def am_series(sp: pd.DataFrame, day: pd.Timestamp) -> tuple[float, float]:
    """(am of D, mean am over earlier days) from gate spreads."""
    days = pd.Series([day - pd.Timedelta(days=k) for k in range(0, 700)])
    L = core_r.lag1_features(sp, days)
    a = L.groupby(L["delivery_utc"].dt.floor("D"))["recent_y12"].first()
    am = float(a.get(day, np.nan))
    hist = a[a.index < day].dropna()
    return (am if np.isfinite(am) else 0.0), (float(hist.mean()) if len(hist) else 0.0)


def fill(side: float, mw: float, lim: float, da: float, real0: float) -> float:
    f = (lim >= da) if side > 0 else (lim <= da)
    net = mw * side if f else 0.0
    return net * (real0 - K * net - da)


def book_pnl(rows: list, d: str, hr: int, s: float, dh: float, h: dict, real0: float, name: str, am: float, win: str):
    for L in LIMITS:
        lad = v2.ladder(s, dh, L, 1, -500.0, 4000.0)
        p = 0.0
        for sd, lim, vol in lad:
            if name.endswith("agg20") and abs(am) > AGG_T:
                lim = 4000.0 if sd == "buy" else -500.0
            p += fill(1.0 if sd == "buy" else -1.0, vol, lim, h["da"], real0)
        rows.append({"win": win, "day": d, "hour": hr, "variant": name, "mw": L, "am": am, "s_hat": s, "pnl": p,
                     "spread": h["realised"] - h["da"]})


def main() -> None:
    rounds = dl.live_rounds()
    lh = pd.read_csv(dl.LIVE)
    lh["t"] = pd.to_datetime(lh["delivery_start"], utc=True)
    sp = dl.all_spreads(rounds, lh)
    P = dl.predictions(lh, sp)
    shat = pd.Series(P["s_hat"].to_numpy(), index=pd.DatetimeIndex(P["delivery_utc"]))
    dhat = dict(zip(pd.DatetimeIndex(P["delivery_utc"]), P["d_hat"]))
    da_live = pd.DataFrame([(pd.Timestamp(f"{d} {h['hour']}:00", tz="UTC"), h["da"]) for d, r in rounds.items()
                            for h in r["hours"] if h.get("da") is not None], columns=["delivery_utc", "da"])
    da_live = pd.concat([lh[["t", "day_ahead_price_eur_mwh"]].set_axis(["delivery_utc", "da"], axis=1), da_live])
    rows, sat = [], []
    for d, r in rounds.items():
        if len(r["hours"]) < 24 or r.get("strategy") != "v2":
            continue
        day = pd.Timestamp(d, tz="UTC")
        gs = dl.gate_spreads(sp, day)
        am, mu = am_series(gs, day)
        g = P[P["day"] == d]
        if len(g) == 24:  # window 1: model replay
            s = cb.shift(gs, shat, day, 0.5, 10.0, 5, 15.0)
            b, n = v2rd.bias(da_live, day - pd.Timedelta(hours=12), dhat)
            b = b if n >= v2rd.MIN_HOURS and np.isfinite(b) and abs(b) <= v2rd.MAX_ABS_BIAS else 0.0
            base = g["s_hat"].to_numpy(float) + (0.0 if s is None else s)
            cands = increments(base, am, mu)
            cands |= {k: cands[v] for k, v in AGG.items()}
            sat += [abs(x) for x in base if abs(x) >= 2 * K * 20]
            for i, h in enumerate(r["hours"]):
                if h.get("realised") is None or h.get("da") is None:
                    continue
                sg = 1.0 if h["side"] == "buy" else -1.0
                real0 = h["realised"] + K * (h["filled"] or 0.0) * sg
                for name, c in cands.items():
                    book_pnl(rows, d, int(h["hour"]), float(c[i]), float(g["d_hat"].iloc[i]) + b, h, real0, name, am, "w1")
                for name in ("v2rb", "v2rb_agg20"):  # same Ŝ, limits off plain D̂ (v2rb_no_dhat base)
                    book_pnl(rows, d, int(h["hour"]), float(cands[name][i]), float(g["d_hat"].iloc[i]), h, real0,
                             "nd_" + name, am, "w1")
        elif day > P["delivery_utc"].max():  # window 2: reconstructed from live book
            S_SAT = float(np.median(sat)) if sat else 15.0
            for h in r["hours"]:
                if h.get("realised") is None or h.get("da") is None or not h.get("side"):
                    continue
                sg = 1.0 if h["side"] == "buy" else -1.0
                real0 = h["realised"] + K * (h["filled"] or 0.0) * sg
                mag = 2 * K * h["mw"] if h["mw"] < 19.999 else max(S_SAT, 2 * K * 20)
                s0 = sg * mag
                # base limit = live limit: choose dh so that ladder(s0, dh) reproduces it
                dh = h["price"] - sg * (mag - K * min(20.0, mag / (2 * K)))
                cands = increments(np.array([s0]), am, mu)
                cands |= {k: cands[v] for k, v in AGG.items()}
                for name, c in cands.items():
                    book_pnl(rows, d, int(h["hour"]), float(c[0]), dh, h, real0, name, am, "w2")
    R = pd.DataFrame(rows)
    OUT.mkdir(exist_ok=True)
    R.to_parquet(OUT / "live_replay.parquet")
    print(f"w1 days {R[R.win == 'w1'].day.nunique()}, w2 days {R[R.win == 'w2'].day.nunique()} "
          f"({R.day.min()}..{R.day.max()})")


if __name__ == "__main__":
    main()
