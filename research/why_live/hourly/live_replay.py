"""Live replay: v2rd / v2rb / v2rb + hourly extras on live days, same fill model, gate masking (product ended by
D−1 12:00) and Ŝ_v2r seed as research/drift_fix/live_replay.py (imported, not modified). Read-only; no API.
Also prints the live per-hour residual spread − Ŝ (v2r and v2rb) with day-level t.

  nice -n 19 .venv/bin/python research/why_live/hourly/live_replay.py
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

from bot import _v2rb_core as cb  # noqa: E402
from bot import strategy_v2 as v2  # noqa: E402
from bot import strategy_v2rd as v2rd  # noqa: E402
import hourly_core as hc  # noqa: E402
from hist_eval import level  # noqa: E402

spec = importlib.util.spec_from_file_location("dfl", ROOT / "research/drift_fix/live_replay.py")
dfl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dfl)
K = v2.K_REAL
LIMITS = (20.0, 60.0, 180.0)


def main() -> None:
    rounds = dfl.live_rounds()
    lh = pd.read_csv(dfl.LIVE)
    lh["t"] = pd.to_datetime(lh["delivery_start"], utc=True)
    sp = dfl.all_spreads(rounds, lh)
    P = pd.read_parquet(ROOT / "research/drift_fix/shat_v2r_live.parquet")
    P["delivery_utc"] = pd.to_datetime(P["delivery_utc"], utc=True)
    shat = pd.Series(P["s_hat"].to_numpy(), index=pd.DatetimeIndex(P["delivery_utc"]))
    dhat = dict(zip(pd.DatetimeIndex(P["delivery_utc"]), P["d_hat"]))
    da_live = pd.DataFrame([(pd.Timestamp(f"{d} {h['hour']}:00", tz="UTC"), h["da"]) for d, r in rounds.items()
                            for h in r["hours"] if h.get("da") is not None], columns=["delivery_utc", "da"])
    da_live = pd.concat([lh[["t", "day_ahead_price_eur_mwh"]].set_axis(["delivery_utc", "da"], axis=1), da_live])
    rows, res = [], []
    for d, r in rounds.items():
        g = P[P["day"] == d]
        if len(g) < 24 or len(r["hours"]) < 24:
            continue
        day = pd.Timestamp(d, tz="UTC")
        gs = dfl.gate_spreads(sp, day)
        t = pd.DatetimeIndex(pd.to_datetime(gs["delivery_utc"], utc=True))
        rr = pd.Series(gs["spread"].to_numpy(float), index=t)
        rr = (rr[~rr.index.duplicated(keep="last")] - shat).dropna()
        M = pd.DataFrame({"d": rr.index.floor("D"), "h": rr.index.hour, "r": rr.to_numpy()}).pivot(
            index="d", columns="h", values="r").reindex(columns=range(24))
        lv = level(M, day)
        ref = cb.shift(gs, shat, day, 0.5, 10.0, 5, 15.0)
        assert abs(lv - (0.0 if ref is None else ref)) < 1e-9, (d, lv, ref)
        b, n = v2rd.bias(da_live, day - pd.Timedelta(hours=12), dhat)
        b = b if n >= v2rd.MIN_HOURS and np.isfinite(b) and abs(b) <= v2rd.MAX_ABS_BIAS else 0.0
        ex = {"v2rd": (np.zeros(24), 0.0), "v2rb": (np.zeros(24), lv)}
        ex |= {nm: (hc.extras(M, day, *p), lv) for nm, p in hc.VARIANTS.items()}
        for h, s0, dh in zip(r["hours"], g["s_hat"], g["d_hat"]):
            if h.get("realised") is None or h.get("da") is None:
                continue
            hr = int(h["hour"])
            spread = h["realised"] - h["da"]
            res.append({"day": d, "hour": hr, "r_v2r": spread - s0, "r_v2rb": spread - s0 - lv})
            real0 = h["realised"] + K * (h["filled"] or 0.0) * (1.0 if h["side"] == "buy" else -1.0)
            for name, (e, l) in ex.items():
                for L in LIMITS:
                    net = 0.0
                    for side, lim, vol in v2.ladder(s0 + l + e[hr], dh + b, L, 1, -500.0, 4000.0):
                        f = lim >= h["da"] if side == "buy" else lim <= h["da"]
                        net += (vol if side == "buy" else -vol) if f else 0.0
                    rows.append({"day": d, "hour": hr, "variant": name, "mw": L, "extra": e[hr], "net": net,
                                 "pnl": net * (real0 - K * net - h["da"])})
    R = pd.DataFrame(rows)
    R.to_parquet(HERE / "out" / "live_replay.parquet")
    E = pd.DataFrame(res)
    E.to_parquet(HERE / "out" / "live_resid.parquet")
    print(f"{R['day'].nunique()} live days {R['day'].min()}..{R['day'].max()}")


if __name__ == "__main__":
    main()
