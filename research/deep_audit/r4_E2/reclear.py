"""E2 step 2: REPLAY re-clear of the pre-registered anchor shifts vs the live HB14 book.
Baseline anchor = D̂ + h14[hour] (live HB14). Arms add a frozen shift (see round4_E2.md). Two sizings:
cap60 = QMAX 60 (rs.ladder at 60 MW); b180 = live β 0.10 conviction sizing at cap 180 (bot.strategy.beta_ladder logic).
PnL per hour = net·(real − K·(net − net_act) − pc), K 0.0195. Paired daily Δ arm − BASE.
Run: .venv/bin/python -I research/deep_audit/r4_E2/reclear.py [frame_dir]"""
import sys
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(HERE))
from bot._v2_backtest import clear_book  # noqa: E402
from bot import strategy_v2rs as rs  # noqa: E402
from diag import frame  # noqa: E402
import pickle  # noqa: E402

FR = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "out"
K = 0.0195; LO, HI = -500.0, 4000.0
ARMS = {  # frozen in round4_E2.md before any PnL
    "A1_LIN": lambda s, h: 0.054 * s,
    "A2_EVE": lambda s, h: 0.175 * s if h >= 16 else 0.0,
    "A3_EVECLIP": lambda s, h: 0.187 * float(np.clip(s, -30, 30)) if h >= 16 else 0.0,
    "A4_SGN": lambda s, h: 1.33 * float(np.sign(s)),
}


def book(s, d, weak, sizing):
    old = rs.WEAK_S; rs.WEAK_S = weak
    try:
        if sizing == "cap60":
            return rs.ladder(s, d, 60.0, 10, LO, HI)
        q = min(180.0, 0.10 * abs(s) / (2 * rs.v2.K_REAL))
        na = min(10, max(1, round(10 * rs.FRAC)))
        off = rs.WEAK_OFF if abs(s) < rs.WEAK_S else rs.OFF
        return rs._tranches(s, d, q * rs.FRAC, na, LO, HI, off) + rs._tranches(s, d, q * (1 - rs.FRAC), 10 - na, LO, HI, 0.0)
    finally:
        rs.WEAK_S = old


def main():
    X = frame(FR).set_index("t")
    hb = {r["t"]: r for r in pickle.load(open(FR / "hours_base.pkl", "rb"))}
    rec = []
    for t, x in X.iterrows():
        r0 = hb[t]; s = float(x.s); weak = 13.0 if x.day >= "2026-01-26" else 0.0
        out = dict(t=t, day=x.day, hour=int(x.hour), s=s)
        for sz in ("cap60", "b180"):
            for nm, f in [("BASE", lambda s, h: 0.0)] + list(ARMS.items()):
                bk = book(s, float(x.anc) + f(s, int(x.hour)), weak, sz)
                _, pc, fb = clear_book(r0["p"], r0["S"], r0["D"], bk)
                net = float(sum(v if o[0] == "buy" else -v for o, v in zip(bk, fb)))
                out[f"{sz}_{nm}"] = net * (r0["real"] - K * (net - r0["net_act"]) - pc)
                out[f"{sz}_{nm}_fill"] = abs(net); out[f"{sz}_{nm}_q"] = sum(o[2] for o in bk)
        rec.append(out)
    R = pd.DataFrame(rec); R.to_pickle("/tmp/r4_E2/reclear_hourly.pkl")
    print("hours", len(R), "days", R.day.nunique(), R.day.min(), R.day.max())


if __name__ == "__main__":
    main()
