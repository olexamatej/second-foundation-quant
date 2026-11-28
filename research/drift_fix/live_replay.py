"""Live replay of v2rb (drift shift on Ŝ_v2r) vs v2r on live days. Read-only; no API.

Ŝ_v2r, D̂ per live day recomputed with the live model (frozen cutoff = t_end) from the released outlook
(research/scripts/live_impact/cache/data_*.json round data; no feeds, so the extras-free fit) and gate spreads (history +
live spreads whose product ended by D−1 12:00). Writes the seed research/drift_fix/shat_v2r_live.parquet.

Book per hour: v2 ladder (n=1) at MW limit L on Ŝ' = Ŝ_v2r + shift, limit vs live DA decides the fill (unfilled = 0),
PnL = net·(realised₀ − K·net − DA), realised₀ = live realised + K·(our live net) (our own impact removed).

  nice -n 19 .venv/bin/python research/drift_fix/live_replay.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from bot import _v1_core as v1  # noqa: E402
from bot import _v2rb_core as cb  # noqa: E402
from bot import strategy_v2 as v2  # noqa: E402
from bot import strategy_v2r as v2r  # noqa: E402
from bot import strategy_v2rd as v2rd  # noqa: E402

K = v2.K_REAL
OUT = Path(__file__).parent
LIVE = ROOT / "research/scripts/live_impact/cache/live_hours.csv"
OUTLOOK: dict[str, dict] = {}
VARIANTS = {"v2r": (0.0, 10.0)} | {f"k{k}_hl{hl:g}": (k, hl) for k in (0.25, 0.5) for hl in (7.0, 10.0, 14.0)}
DADJ = {"v2rd": "v2r", "v2rb": "k0.5_hl10"}  # v2rd's D̂-bias limits on top of these Ŝ variants
LIMITS = (20.0, 60.0, 180.0)


def live_rounds() -> dict[str, dict]:
    rows = {}
    for line in (ROOT / "runs/live/pnl.jsonl").read_text().splitlines():
        r = json.loads(line)
        if not r.get("voided_by"):
            rows[r["round"]] = r
    return {r["day"]: r for r in sorted(rows.values(), key=lambda r: r["day"])}


def all_spreads(rounds, lh) -> pd.DataFrame:
    out = [(pd.Timestamp(f"{d} {h['hour']}:00", tz="UTC"), h["realised"] - h["da"])
           for d, r in rounds.items() for h in r["hours"] if h.get("realised") is not None and h.get("da") is not None]
    live = pd.DataFrame(out, columns=["delivery_utc", "spread"])
    x = lh[lh["realised_available"]][["t", "spread_eur_mwh"]].set_axis(["delivery_utc", "spread"], axis=1)
    s = pd.concat([v1.history_spreads(), x, live], ignore_index=True)
    return s.drop_duplicates("delivery_utc", keep="last").sort_values("delivery_utc", ignore_index=True)


def gate_spreads(sp: pd.DataFrame, day: pd.Timestamp) -> pd.DataFrame:
    return sp[sp["delivery_utc"] + pd.Timedelta(hours=1) <= day - pd.Timedelta(hours=12)]


def outlooks() -> dict[str, dict]:
    out = {}
    for f in sorted(LIVE.parent.glob("data_*.json")):
        for o in json.loads(f.read_text())["outlook"]:
            out[str(pd.Timestamp(o["delivery_utc"]).tz_convert("UTC"))] = o
    return out


def predictions(lh, sp) -> pd.DataFrame:
    global OUTLOOK
    OUTLOOK = outlooks()
    ot = pd.DataFrame({"t": pd.to_datetime(list(OUTLOOK), utc=True)})
    ot["day"] = ot["t"].dt.strftime("%Y-%m-%d")
    rows = []
    for d, g in ot.sort_values("t").groupby("day"):
        if len(g) < 24:
            continue
        day = pd.Timestamp(d, tz="UTC")
        products = [str(t) for t in g["t"]]
        outlook = [OUTLOOK[str(t)] for t in g["t"]]
        brief = {"products": products, "outlook": outlook, "simulated_gate_at": str(day - pd.Timedelta(hours=12)),
                 "order_constraints": {"price_floor_eur_mwh": -500.0, "price_cap_eur_mwh": 4000.0,
                                       "max_buy_mw_per_product": 20.0, "max_sell_mw_per_product": 20.0,
                                       "max_orders_per_side_per_product": 1}}
        p = v2r.predict(brief, gate_spreads(sp, day))
        if p is None:
            print("no v2r prediction", d)
            continue
        rows.append(p.assign(day=d))
    return pd.concat(rows, ignore_index=True)


def main() -> None:
    rounds = live_rounds()
    lh = pd.read_csv(LIVE)
    lh["t"] = pd.to_datetime(lh["delivery_start"], utc=True)
    lh["day"] = lh["t"].dt.strftime("%Y-%m-%d")
    sp = all_spreads(rounds, lh)
    P = predictions(lh, sp)
    P[["delivery_utc", "s_hat", "d_hat", "day"]].to_parquet(OUT / "shat_v2r_live.parquet")
    shat = pd.Series(P["s_hat"].to_numpy(), index=pd.DatetimeIndex(P["delivery_utc"]))
    dhat = dict(zip(pd.DatetimeIndex(P["delivery_utc"]), P["d_hat"]))
    da_live = pd.DataFrame([(pd.Timestamp(f"{d} {h['hour']}:00", tz="UTC"), h["da"]) for d, r in rounds.items()
                            for h in r["hours"] if h.get("da") is not None], columns=["delivery_utc", "da"])
    da_live = pd.concat([lh[["t", "day_ahead_price_eur_mwh"]].set_axis(["delivery_utc", "da"], axis=1), da_live])
    rows = []
    for d, r in rounds.items():
        g = P[P["day"] == d]
        if len(g) < 24 or len(r["hours"]) < 24:
            continue
        day = pd.Timestamp(d, tz="UTC")
        gs = gate_spreads(sp, day)
        shifts = {}
        for name, (k, hl) in VARIANTS.items():
            s = cb.shift(gs, shat, day, k, hl, 5, 15.0)
            shifts[name] = 0.0 if s is None else s
        b, n = v2rd.bias(da_live, day - pd.Timedelta(hours=12), dhat)
        b = b if n >= v2rd.MIN_HOURS and np.isfinite(b) and abs(b) <= v2rd.MAX_ABS_BIAS else 0.0
        bias = {name: 0.0 for name in shifts} | {dn: b for dn in DADJ}
        shifts |= {dn: shifts[base] for dn, base in DADJ.items()}
        for h, s0, dh in zip(r["hours"], g["s_hat"], g["d_hat"]):
            if h.get("realised") is None or h.get("da") is None:
                continue
            sg_live = 1.0 if h["side"] == "buy" else -1.0
            real0 = h["realised"] + K * (h["filled"] or 0.0) * sg_live
            for name, sh in shifts.items():
                for L in LIMITS:
                    lad = v2.ladder(s0 + sh, dh + bias[name], L, 1, -500.0, 4000.0)
                    net = 0.0
                    for side, lim, vol in lad:
                        f = lim >= h["da"] if side == "buy" else lim <= h["da"]
                        net += (vol if side == "buy" else -vol) if f else 0.0
                    rows.append({"day": d, "hour": int(h["hour"]), "variant": name, "mw": L, "shift": sh, "bias": bias[name],
                                 "s_hat": s0 + sh, "spread": h["realised"] - h["da"], "net": net,
                                 "pnl": net * (real0 - K * net - h["da"])})
    R = pd.DataFrame(rows)
    R.to_parquet(OUT / "live_replay.parquet")
    print(f"{R['day'].nunique()} live days {R['day'].min()}..{R['day'].max()}")


if __name__ == "__main__":
    main()
