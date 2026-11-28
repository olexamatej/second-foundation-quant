"""Live replay of sizing variants on v2rb's Ŝ (the live, β≈0 world). Read-only; no API.

Inputs: research/drift_fix/shat_v2r_live.parquet (Ŝ_v2r, D̂ per live hour) + live_replay.parquet (v2rb shift, v2rd bias
per day) + runs/live/pnl.jsonl (live DA, realised, our fills). Our own live impact is removed:
DA₀ = DA − KDA·own_net, realised₀ = realised + KREAL·own_net. A book fills tranche by tranche, most aggressive first,
while its limit clears DA₀ + KDA·(cumulative net); PnL = net·(realised₀ − KREAL·net − DA').

  nice -n 19 .venv/bin/python research/sizing/live_replay.py --variants base q20_0 agg20_0.5
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).parent))

from evaluate import PROF20, sizer  # noqa: E402

KREAL, KDA = 0.0195, 0.0087


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--variants", nargs="+", default=["base"])
    ap.add_argument("--limits", nargs="+", type=float, default=[60.0, 180.0])
    ap.add_argument("--max-orders", type=int, default=10)
    ap.add_argument("--kreal", type=float, default=KREAL)
    ap.add_argument("--kda", type=float, default=KDA)
    ap.add_argument("--no-dhat", action="store_true")  # limits off plain D̂ (runs/rehearsal/strategy_v2rb_no_dhat.py)
    ap.add_argument("--out", type=Path, default=Path("runs/research/sizing/live"))
    a = ap.parse_args()
    P = pd.read_parquet(ROOT / "research/drift_fix/shat_v2r_live.parquet")
    lr = pd.read_parquet(ROOT / "research/drift_fix/live_replay.parquet")
    sb = lr[(lr["variant"] == "v2rb")].groupby("day")[["shift", "bias"]].first()
    rounds = {}
    for line in (ROOT / "runs/live/pnl.jsonl").read_text().splitlines():
        r = json.loads(line)
        if r.get("voided_by") is None:
            rounds[r["day"]] = r  # last revision of a day wins
    rows = []
    for d, r in sorted(rounds.items()):
        g = P[P["day"] == d].set_index("delivery_utc")
        if d not in sb.index or len(g) < 24 or len(r["hours"]) < 24:
            continue
        sh, b = sb.loc[d, "shift"], 0.0 if a.no_dhat else sb.loc[d, "bias"]
        for h in r["hours"]:
            if h.get("realised") is None or h.get("da") is None:
                continue
            t = pd.Timestamp(f"{d} {h['hour']}:00", tz="UTC")
            if t not in g.index:
                continue
            own = (h["filled"] or 0.0) * (1.0 if h["side"] == "buy" else -1.0)
            real0, da0 = h["realised"] + a.kreal * own, h["da"] - a.kda * own
            s, dh = g.at[t, "s_hat"] + sh, g.at[t, "d_hat"] + b
            for v in a.variants:
                fn = sizer(v)
                for L in a.limits:
                    F = PROF20[t.hour] * L / 20.0
                    ob = fn(s, dh, L, a.max_orders, -500.0, 4000.0, F)
                    ob = sorted(ob, key=lambda o: -o[1] if o[0] == "buy" else o[1])
                    net = 0.0
                    for side, lim, vol in ob:
                        sg = 1.0 if side == "buy" else -1.0
                        dap = da0 + a.kda * (net + sg * vol)
                        if (lim >= dap) if sg > 0 else (lim <= dap):
                            net += sg * vol
                        else:
                            break
                    dap = da0 + a.kda * net
                    rows.append({"day": d, "hour": t.hour, "variant": v, "limit": L, "net": net,
                                 "pnl": net * (real0 - a.kreal * net - dap)})
    R = pd.DataFrame(rows)
    a.out.mkdir(parents=True, exist_ok=True)
    R.to_parquet(a.out / "hourly.parquet")
    D = R.groupby(["variant", "limit", "day"])["pnl"].sum().reset_index()
    base = D[D.variant == "base"].set_index(["limit", "day"])["pnl"]
    print(f"{D.day.nunique()} live days {D.day.min()}..{D.day.max()}")
    for (v, L), x in D.groupby(["variant", "limit"]):
        x = x.set_index(["limit", "day"])["pnl"]
        dd = (x - base.reindex(x.index)).dropna()
        cum = x.cumsum()
        t = dd.mean() / dd.std() * np.sqrt(len(dd)) if dd.std() > 0 else 0.0
        print(json.dumps({"variant": v, "limit": L, "total": round(x.sum()), "worst": round(x.min()),
                          "maxdd": round(float((cum - cum.cummax()).min())), "vs_base/day": round(dd.mean()),
                          "t": round(float(t), 2), "better%": round(float((dd > 0).mean() * 100))}))


if __name__ == "__main__":
    main()
