"""Live replay of sizing variants on the late live days (03-15+), using the live bot's own stores. Read-only; no API.

Ŝ_v2r per hour: runs/live/v2rb_shat.jsonl (what the live v2rb recorded), D̂: runs/live/v2rd_dhat.jsonl (last write).
The day's v2rb drift shift and v2rd bias are fitted from the live 20 MW / 1-order book in runs/live/pnl.jsonl:
price − D̂ = sgn·(|Ŝ_v2r + shift| − K·q) + bias, q = min(20, |Ŝ'|/2K) (grid over shift, bias in closed form).
Fills and PnL as research/sizing/live_replay.py. Bases: v2rb (limits off D̂ + bias) and no_dhat (off D̂).

  nice -n 19 .venv/bin/python research/sizing/live_replay_late.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).parent))

from evaluate import K0, sizer  # noqa: E402

KREAL, KDA = 0.0195, 0.0087
VARIANTS = ["base", "agg20_0.5", "top10"]


def live_shifts(days) -> dict[str, float]:
    """The v2rb drift shift per day as the live bot computes it: _v2rb_core.shift on the live Ŝ store (seed +
    runs/live/v2rb_shat.jsonl) and the gate spreads (history + live_hours + live pnl.jsonl)."""
    import os
    os.environ.setdefault("SF_V2RB_SHAT", str(ROOT / "runs/live/v2rb_shat.jsonl"))
    from bot import _v1_core as v1
    from bot import _v2rb_core as cb
    st = cb.store()
    out = []
    for line in (ROOT / "runs/live/pnl.jsonl").read_text().splitlines():
        r = json.loads(line)
        if r.get("voided_by"):
            continue
        out += [(pd.Timestamp(f"{r['day']} {h['hour']}:00", tz="UTC"), h["realised"] - h["da"]) for h in r["hours"]
                if h.get("realised") is not None and h.get("da") is not None]
    lh = pd.read_csv(ROOT / "research/scripts/live_impact/cache/live_hours.csv")
    lh["t"] = pd.to_datetime(lh["delivery_start"], utc=True)
    sp = pd.concat([v1.history_spreads(), lh[lh["realised_available"]][["t", "spread_eur_mwh"]].set_axis(
        ["delivery_utc", "spread"], axis=1), pd.DataFrame(out, columns=["delivery_utc", "spread"])])
    sp = sp.drop_duplicates("delivery_utc", keep="last").sort_values("delivery_utc", ignore_index=True)
    res = {}
    for d in days:
        day = pd.Timestamp(d, tz="UTC")
        gs = sp[sp["delivery_utc"] + pd.Timedelta(hours=1) <= day - pd.Timedelta(hours=12)]
        res[d] = cb.shift(gs, st, day, 0.5, 10.0, 5, 15.0) or 0.0
    return res


def fit(s0, dh, price, side, mw, shifts=None):
    """(shift, bias, rmse, side_agree) best matching the live 1-order book."""
    sg = np.where(side == "buy", 1.0, -1.0)
    best = None
    for sh in (np.arange(-15.0, 15.0001, 0.05) if shifts is None else shifts):
        s = s0 + sh
        q = np.minimum(mw.max(), np.abs(s) / (2 * K0))
        pred = sg * (np.abs(s) - K0 * q)
        b = float(np.mean(price - dh - pred))
        e = float(np.sqrt(np.mean((price - dh - pred - b) ** 2)))
        agree = float(np.mean(np.sign(s) == sg))
        key = (-agree, e)
        if best is None or key < best[0]:
            best = (key, sh, b, e, agree)
    return best[1:]


def main() -> None:
    sh_ = pd.read_json(ROOT / "runs/live/v2rb_shat.jsonl", lines=True)
    sh_["t"] = pd.to_datetime(sh_["delivery_utc"], utc=True)
    S = sh_.drop_duplicates("t", keep="last").set_index("t")["s_hat"]
    dh_ = pd.read_json(ROOT / "runs/live/v2rd_dhat.jsonl", lines=True)
    dh_["t"] = pd.to_datetime(dh_["delivery_utc"], utc=True)
    D = dh_.drop_duplicates("t", keep="last").set_index("t")["d_hat"]
    rounds = {}
    for line in (ROOT / "runs/live/pnl.jsonl").read_text().splitlines():
        r = json.loads(line)
        if not r.get("voided_by"):
            rounds[r["day"]] = r
    rows, fits = [], []
    LS = live_shifts([d for d in rounds if d >= "2025-03-15"])
    for d, r in sorted(rounds.items()):
        H = pd.DataFrame(r["hours"])
        H["t"] = pd.to_datetime(d + " " + H["hour"] + ":00", utc=True)
        H = H[H["t"].isin(S.index) & H["t"].isin(D.index) & H["realised"].notna() & H["da"].notna()]
        if len(H) < 20:
            continue
        s0, dh = S.loc[H["t"]].to_numpy(), D.loc[H["t"]].to_numpy()
        px_, sd_, mw_ = H["price"].to_numpy(), H["side"].to_numpy(), H["mw"].to_numpy()
        free = fit(s0, dh, px_, sd_, mw_)[0]
        shift, bias, rmse, agree = fit(s0, dh, px_, sd_, mw_, [LS.get(d, 0.0)])
        fits.append({"day": d, "hours": len(H), "shift": round(shift, 2), "fit_shift": round(free, 2), "bias": round(bias, 2),
                     "rmse": round(rmse, 3), "side_agree": agree, "live_pnl": round(r["pnl_eur"])})
        for h, s, dd in zip(H.itertuples(), s0 + shift, dh):
            own = (h.filled or 0.0) * (1.0 if h.side == "buy" else -1.0)
            real0, da0 = h.realised + KREAL * own, h.da - KDA * own
            for base, b in (("v2rb", bias), ("no_dhat", 0.0)):
                for v in VARIANTS:
                    for L in (60.0, 180.0):
                        ob = sizer(v)(s, dd + b, L, 10, -500.0, 4000.0)
                        ob = sorted(ob, key=lambda o: -o[1] if o[0] == "buy" else o[1])
                        net = 0.0
                        for side, lim, vol in ob:
                            sg = 1.0 if side == "buy" else -1.0
                            if (lim >= da0 + KDA * (net + sg * vol)) if sg > 0 else (lim <= da0 + KDA * (net + sg * vol)):
                                net += sg * vol
                            else:
                                break
                        rows.append({"day": d, "base": base, "variant": v, "limit": L,
                                     "pnl": net * (real0 - KREAL * net - (da0 + KDA * net))})
    print(pd.DataFrame(fits).to_string(index=False))
    out = ROOT / "runs/research/sizing/live_late"
    out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).groupby(["base", "variant", "limit", "day"])["pnl"].sum().reset_index().to_parquet(out / "daily.parquet")
    pd.DataFrame(fits).to_parquet(out / "fits.parquet")
    R = pd.DataFrame(rows).groupby(["base", "variant", "limit", "day"])["pnl"].sum().unstack("day").round(-2)
    R["total"] = R.sum(axis=1)
    print((R / 1000).round(1).to_string())


if __name__ == "__main__":
    main()
