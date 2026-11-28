"""Live 60 MW days: overlays (wind level, nuclear thermal) vs clean v2rs, long tilt Ŝ + c, and drift K/cap.

Read-only, no API. Inputs: $SF_SNAP (copied read-only from sf-vm:…/runs/live/: pnl.jsonl, v2rd_dhat.jsonl,
v2rb_shat.jsonl, bot.jsonl, fuel_anchor.json).

Per live hour, the live Ŝ (with every overlay) is inverted from the live limits as in research/shadow_eval
(D̂ store + v2rd bias, + the fuel move on fuel-active sides). The clean Ŝ is Ŝ_v2r from the live store plus the
v2rb drift shift (_v2rb_core.shift, K 0.5, cap 15). overlay = live − clean. wind_level is one constant per day,
so wind = the day's median overlay and thermal = overlay − wind (thermal is exactly 0 on hours with no returning
nuclear outage). The solar term (on until 483dbfc) cannot be rebuilt here: there are no feed caches for these
days, so "clean" means solar off.

Every variant is a v2rs book (bot/strategy_v2rs.ladder) at 60 or 180 MW / 10 orders off D̂ + bias, fuel off
(as live now). Settlement as research/sizing/live_replay_late.py: remove our own impact (DA0 = DA − K_DA·own,
real0 = realised + K_REAL·own), fill the most aggressive tranches first while the limit crosses DA0 + K_DA·net,
PnL = net·(real0 − K_REAL·net − DA0 − K_DA·net).

  SF_SNAP=/tmp/sfvm .venv/bin/python research/sizing/overlay_tilt.py [--from 2025-07-31] [--to 2025-08-28]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from bot import _v2rb_core as cb, strategy_v2rd as v2rd  # noqa: E402
from research.shadow_eval import evaluate as se  # noqa: E402

KDA, KREAL = 0.0087, 0.0195
SNAP = se.SNAP


def store() -> pd.Series:
    s = pd.read_json(SNAP / "v2rb_shat.jsonl", lines=True)
    s["t"] = pd.to_datetime(s["delivery_utc"], utc=True)
    return s.drop_duplicates("t", keep="last").set_index("t")["s_hat"]


def spreads(days: dict) -> pd.DataFrame:
    """Settled spreads = history (seed in _v2rb_core) + live realised − DA."""
    out = [(pd.Timestamp(f"{d} {h['hour']}:00", tz="UTC"), h["realised"] - h["da"]) for d, r in days.items()
           for h in r["hours"] if h.get("realised") is not None and h.get("da") is not None]
    live = pd.DataFrame(out, columns=["delivery_utc", "spread"]).drop_duplicates("delivery_utc")
    from bot import _v1_core as v1
    hist = v1.history_spreads()
    hist = hist[hist["delivery_utc"] < live["delivery_utc"].min()]
    return pd.concat([hist[["delivery_utc", "spread"]], live]).sort_values("delivery_utc").reset_index(drop=True)


def settle(tr, da, real, own):
    real0, da0 = real + KREAL * own, da - KDA * own
    tr = sorted(tr, key=lambda o: -o[1] if o[0] == "buy" else o[1])
    net = 0.0
    for side, lim, vol in tr:
        sg = 1.0 if side == "buy" else -1.0
        px = da0 + KDA * (net + sg * vol)
        if (lim >= px) if sg > 0 else (lim <= px):
            net += sg * vol
        else:
            break
    return net * (real0 - KREAL * net - da0 - KDA * net)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="d0", default="2025-07-31")
    ap.add_argument("--to", dest="d1", default="2025-08-28")
    a = ap.parse_args()
    days = se.live_days()
    da_known = se.known_da(days)
    dh = se.dhat_store()
    modes, frec, frec_days = se.fuel_info()
    S = store()
    sp = spreads(days)
    st = cb.store()  # seed + live store via SF_V2RB_SHAT
    sel = [d for d in sorted(days) if a.d0 <= d <= a.d1]
    drift = {}
    for d in sel:
        D = pd.Timestamp(d, tz="UTC")
        gs = sp[sp["delivery_utc"] + pd.Timedelta(hours=1) <= D - pd.Timedelta(hours=12)]
        for k, cap in ((0.5, 15.0), (0.75, 15.0), (1.0, 15.0), (0.5, 30.0), (1.0, 30.0)):
            drift[(d, k, cap)] = cb.shift(gs, st, D, k, 10.0, 5, cap) or 0.0
    rows, hrs, skipped = [], [], []
    for d in sel:
        r = days[d]
        D = pd.Timestamp(d, tz="UTC")
        known = da_known[da_known.delivery_utc < D]
        b, nb = v2rd.bias(known, D - pd.Timedelta(hours=12), dh)
        if nb < v2rd.MIN_HOURS or not np.isfinite(b) or abs(b) > v2rd.MAX_ABS_BIAS:
            b = 0.0
        cap, n = se.limits_for(r)
        fuel_sides = modes.get(d, set())
        if fuel_sides and d not in frec_days:
            skipped.append((d, "fuel active, no record")); continue
        by_h = {}
        for h in r["hours"]:
            by_h.setdefault(int(h["hour"]), []).append(h)
        recs = []
        for hour, hs in sorted(by_h.items()):
            t = D + pd.Timedelta(hours=hour)
            if hs[0].get("realised") is None or t not in dh or t not in S.index:
                continue
            live = [(h["side"], float(h["price"]), float(h["mw"])) for h in hs]
            if len({x[0] for x in live}) != 1:
                continue
            side = live[0][0]
            ref0 = dh[t] + b
            ref_f = ref0 + (frec.get((d, hour, side), 0.0) if side in fuel_sides else 0.0)
            s, ref, capped, _ = se.infer(live, ref_f, cap, n)
            if not np.isfinite(s):
                continue
            own = (1.0 if side == "buy" else -1.0) * sum(float(h["filled"] or 0.0) for h in hs)
            recs.append(dict(day=d, hour=hour, s_live=s, capped=capped, s_v2r=float(S[t]), ref=ref0, ref_f=ref_f,
                             da=hs[0]["da"], real=hs[0]["realised"], own=own, live_pnl=sum(h["pnl"] or 0 for h in hs)))
        if len(recs) < 20:
            skipped.append((d, f"{len(recs)} h")); continue
        H = pd.DataFrame(recs)
        H["clean"] = H["s_v2r"] + drift[(d, 0.5, 15.0)]
        ov = H["s_live"] - H["clean"]
        # capped hours only bound |Ŝ| from below: estimate the wind constant on uncapped hours
        unc = ov[~H["capped"]]
        H["wind"] = float(unc.median()) if len(unc) else float(ov.median())
        H["thermal"] = np.where(H["capped"], 0.0, ov - H["wind"])
        hrs.append(H)
        V = {"live": H["s_live"], "clean": H["clean"], "no_wind": H["s_live"] - H["wind"],
             "no_thermal": H["s_live"] - H["thermal"]}
        for c in (5, 10, 15):
            V[f"tilt{c}"] = H["s_live"] + c
            V[f"clean_tilt{c}"] = H["clean"] + c
        for k, cp in ((0.75, 15.0), (1.0, 15.0), (0.5, 30.0), (1.0, 30.0)):
            V[f"drift_k{k}_cap{int(cp)}"] = H["s_live"] - drift[(d, 0.5, 15.0)] + drift[(d, k, cp)]
        for name, sv in V.items():
            for L in (60.0, 180.0):
                p = sum(settle(se.book(float(s_), ref, L, 10), da, real, own)
                        for s_, ref, da, real, own in zip(sv, H["ref"], H["da"], H["real"], H["own"]))
                rows.append({"day": d, "variant": name, "limit": L, "pnl": p})
        # reproduction of the logged live pnl at the actual limits, with the fuel ref
        p = sum(settle(se.book(float(s_), ref, cap, n), da, real, own)
                for s_, ref, da, real, own in zip(H["s_live"], H["ref_f"], H["da"], H["real"], H["own"]))
        rows.append({"day": d, "variant": "repro_actual", "limit": cap, "pnl": p})
        rows.append({"day": d, "variant": "logged", "limit": cap, "pnl": float(H["live_pnl"].sum())})
    R = pd.DataFrame(rows)
    Hh = pd.concat(hrs)
    out = ROOT / "runs/research/sizing/overlay_tilt"
    out.mkdir(parents=True, exist_ok=True)
    R.to_parquet(out / "daily.parquet")
    Hh.to_parquet(out / "hours.parquet")
    print("skipped:", skipped)
    rp = R[R.variant.isin(["repro_actual", "logged"])].pivot(index="day", columns="variant", values="pnl")
    print(f"reproduction vs logged (actual limits): corr {rp.corr().iloc[0, 1]:.3f}, "
          f"mean {rp['repro_actual'].mean():.0f} vs {rp['logged'].mean():.0f} €/day")
    ovd = Hh.groupby("day").agg(wind=("wind", "first"), thermal=("thermal", "mean"), drift=("clean", "size"),
                                spread=("real", "mean"))
    ovd["spread"] = Hh.assign(sp=Hh["real"] - Hh["da"]).groupby("day")["sp"].mean()
    ovd["drift"] = [drift[(d, 0.5, 15.0)] for d in ovd.index]
    ovd["s_live"] = Hh.groupby("day")["s_live"].mean()
    print(ovd.round(1).to_string())
    for L in (60.0, 180.0):
        P = R[R.limit == L].pivot(index="day", columns="variant", values="pnl")
        base = P["live"]
        print(f"\n== {int(L)} MW / 10, {len(P)} days; live {base.mean():,.0f} €/day")
        for v in P.columns:
            if v == "live":
                continue
            x = P[v] - base
            top = x.sort_values(ascending=False).iloc[5:].mean()
            print(f"{v:>20s}  Δ {x.mean():>8,.0f} €/d  t {se.tstat(x):5.2f}  +days {int((x > 0).sum()):2d}/{len(x)}"
                  f"  drop-top5 {top:>8,.0f}")
    (out / "README.txt").write_text(json.dumps({"from": a.d0, "to": a.d1, "snap": str(SNAP)}))


if __name__ == "__main__":
    main()
