"""Replay v2 (no feeds) on live days with and without the crowd correction. Read-only, no API.

  .venv/bin/python research/scripts/crowd/replay.py [--scales 1,3,9]

Inputs: research/scripts/live_impact/cache/{data_*.json, live_hours.csv} (GET cache of the live-impact thread).
Per live day D: brief from D's outlook, spreads = history + live hours ended by gate, Ŝ/D̂ from strategy_v2.predict,
F̂ from _v3_crowd.flow_profile (days <= D−2), book from strategy_v2.ladder (n = 1, limit 20·scale).

Counterfactual settlement at scale s (limit 20·s, teams scale their volume by s):
  DA_cf  = DA_live                                  (our and the crowd's extra DA impact ignored; same for both books)
  R_cf   = R_live + K·own_live − K·q − K·(s−1)·F    world "teams count" (hypothesis)
  R_cf   = R_live + K·own_live − K·q                world "only own counts" (crowd term absent)
  fill: buy if limit >= DA_cf, sell if limit <= DA_cf.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from bot import _v1_core as v1  # noqa: E402
from bot import _v3_crowd as crowd  # noqa: E402
from bot import strategy_v2 as s2  # noqa: E402

CACHE = ROOT / "research/scripts/live_impact/cache"
K = crowd.K_REAL
BASE_LIMIT = 20.0


def live_tables():
    mk, ol, own = [], [], []
    for f in sorted(CACHE.glob("data_*.json")):
        d = json.loads(f.read_text())
        mk += d["market"]; ol += d["outlook"]; own += d["own_results"]
    key = "delivery_start"
    mk = pd.DataFrame(mk).drop_duplicates(key)
    mk["delivery_utc"] = pd.to_datetime(mk[key], utc=True)
    ol = pd.DataFrame(ol).drop_duplicates(key)
    own = pd.DataFrame(own).drop_duplicates(key)
    own["delivery_utc"] = pd.to_datetime(own[key], utc=True)
    return mk, ol, own.set_index("delivery_utc")["net_energy_mwh"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--scales", default="1,3,9")
    args = ap.parse_args()
    mk, ol, own = live_tables()
    lh = pd.read_csv(CACHE / "live_hours.csv", parse_dates=["delivery_start"]).set_index("delivery_start")
    lh.index = pd.to_datetime(lh.index, utc=True)
    lh["others"] = crowd.others_flow(lh.team_net, lh.own_net)
    past = pd.DataFrame({"day": lh.index.floor("D").tz_localize(None), "hour": lh.index.hour,
                         "others_mw": lh.others.values, "limit_mw": BASE_LIMIT})
    hist = v1.history_spreads()
    live_sp = pd.DataFrame({"delivery_utc": mk.delivery_utc, "spread": mk.spread_eur_mwh,
                            "end": pd.to_datetime(mk.delivery_end, utc=True)})
    rows = []
    days = sorted(lh.index.floor("D").unique())
    for d in days:
        products = [d + pd.Timedelta(hours=h) for h in range(24)]
        gate = d - pd.Timedelta(hours=12)
        o = ol[pd.to_datetime(ol.delivery_start, utc=True).isin(products)]
        if len(o) < 24 or not all(p in lh.index for p in products):
            continue
        brief = {"products": [str(p) for p in products], "simulated_gate_at": str(gate),
                 "outlook": o.to_dict("records")}
        known = live_sp[(live_sp.end <= gate) & live_sp.spread.notna()][["delivery_utc", "spread"]]
        pred = s2.predict(brief, pd.concat([hist, known], ignore_index=True))
        if pred is None:
            print("no pred", d); continue
        fhat = crowd.flow_profile(past, d.tz_localize(None), BASE_LIMIT).values
        for h, p in enumerate(products):
            r = lh.loc[p]
            rows.append(dict(day=d.date(), h=h, s_hat=pred.s_hat.iloc[h], d_hat=pred.d_hat.iloc[h], fhat=fhat[h],
                             F=r.others, own=float(own.get(p, 0.0)), da=r.day_ahead_price_eur_mwh,
                             R=r.settlement_price_eur_mwh))
    df = pd.DataFrame(rows)
    print(f"days {df.day.nunique()}, hours {len(df)}; corr(F̂, F) {df[['fhat', 'F']].corr().iloc[0, 1]:+.2f}, "
          f"F̂ mean {df.fhat.mean():.1f} sd {df.fhat.std():.1f}")
    out = []
    for s in [float(x) for x in args.scales.split(",")]:
        lim = BASE_LIMIT * s
        for world in ("teams count", "only own"):
            res = {}
            for book in ("v2", "v2+crowd"):
                pnl = []; vol = []; flips = 0
                for r in df.itertuples():
                    sh = r.s_hat if book == "v2" else float(crowd.adjust_spread(r.s_hat, s * r.fhat))
                    if book == "v2+crowd" and np.sign(sh) != np.sign(r.s_hat):
                        flips += 1
                    lad = s2.ladder(sh, r.d_hat, lim, 1, -500.0, 1200.0)
                    q = 0.0
                    for side, price, v in lad:
                        if (side == "buy" and price >= r.da) or (side == "sell" and price <= r.da):
                            q += v if side == "buy" else -v
                    R = r.R + K * r.own - K * q - (K * (s - 1) * r.F if world == "teams count" else 0.0)
                    pnl.append(q * (R - r.da)); vol.append(abs(q))
                pnl = np.array(pnl)
                res[book] = (pnl.sum(), np.abs(vol).sum(), flips)
            daily = None
            out.append(dict(scale=s, limit=lim, world=world, v2=res["v2"][0], crowd=res["v2+crowd"][0],
                            diff=res["v2+crowd"][0] - res["v2"][0], mwh_v2=res["v2"][1], mwh_crowd=res["v2+crowd"][1],
                            side_flips=res["v2+crowd"][2]))
    t = pd.DataFrame(out)
    t["diff_per_day"] = t["diff"] / df.day.nunique()
    print(t.round(0).to_string(index=False))
    # how much the book changes at scale 1: MW change per hour
    dq = []
    for r in df.itertuples():
        a = sum(v for _, _, v in s2.ladder(r.s_hat, r.d_hat, 20, 1, -500, 1200))
        b = sum(v for _, _, v in s2.ladder(float(crowd.adjust_spread(r.s_hat, r.fhat)), r.d_hat, 20, 1, -500, 1200))
        dq.append(abs(a - b))
    print("scale 1: mean |Δ order MW| per hour", round(float(np.mean(dq)), 2), "| mean |K·F̂|", round(float(np.mean(np.abs(K * df.fhat))), 2),
          "EUR/MWh vs mean |Ŝ|", round(float(df.s_hat.abs().mean()), 1))
    df.to_csv(Path(__file__).parent / "replay_hours.csv", index=False)


if __name__ == "__main__":
    main()
