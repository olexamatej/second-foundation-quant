"""Tie-break v2rb / v2rs / no_dhat on all replayed live days (early 01-05..02-12 + late 03-15+). Read-only.

Paired daily differences vs v2rb's ladder at 60/180 MW, rolling 10-day sums, and the day's v2rd bias (the shift
used for limits) next to the day's realised DA − D̂ (what the bias tried to predict).
Needs: research/sizing/live_replay.py outputs runs/research/sizing/live (v2rb base) and live_nd (--no-dhat), and
research/sizing/live_replay_late.py output runs/research/sizing/live_late.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
R = ROOT / "runs/research/sizing"


def main() -> None:
    e1 = pd.read_parquet(R / "live/hourly.parquet").assign(base="v2rb")
    e2 = pd.read_parquet(R / "live_nd/hourly.parquet").assign(base="no_dhat")
    early = pd.concat([e1, e2]).groupby(["base", "variant", "limit", "day"])["pnl"].sum().reset_index()
    late = pd.read_parquet(R / "live_late/daily.parquet")
    D = pd.concat([early, late])
    P = D.pivot_table(index=["limit", "day"], columns=["base", "variant"], values="pnl")
    out = pd.DataFrame({"nd-v2rb": P[("no_dhat", "base")] - P[("v2rb", "base")],
                        "v2rs-v2rb": P[("v2rb", "agg20_0.5")] - P[("v2rb", "base")],
                        "v2rb": P[("v2rb", "base")]}).dropna()
    # bias per day: early from research/drift_fix/live_replay.parquet (v2rb rows), late from the fit
    lr = pd.read_parquet(ROOT / "research/drift_fix/live_replay.parquet")
    b = lr[lr["variant"] == "v2rb"].groupby("day")["bias"].first()
    b = pd.concat([b, pd.read_parquet(R / "live_late/fits.parquet").set_index("day")["bias"]])
    b = b[~b.index.duplicated(keep="last")]
    # realised DA − D̂ per day: D̂ early from shat_v2r_live, late from runs/live/v2rd_dhat.jsonl
    dh = pd.read_parquet(ROOT / "research/drift_fix/shat_v2r_live.parquet")
    dh = pd.Series(dh["d_hat"].to_numpy(), index=pd.to_datetime(dh["delivery_utc"], utc=True))
    x = pd.read_json(ROOT / "runs/live/v2rd_dhat.jsonl", lines=True)
    x["t"] = pd.to_datetime(x["delivery_utc"], utc=True)
    dh = pd.concat([dh, x.drop_duplicates("t", keep="last").set_index("t")["d_hat"]])
    dh = dh[~dh.index.duplicated(keep="last")]
    err = {}
    for line in (ROOT / "runs/live/pnl.jsonl").read_text().splitlines():
        r = json.loads(line)
        if r.get("voided_by"):
            continue
        v = [h["da"] - dh[t] for h in r["hours"] if h.get("da") is not None
             and (t := pd.Timestamp(f"{r['day']} {h['hour']}:00", tz="UTC")) in dh.index]
        if len(v) >= 12:
            err[r["day"]] = float(np.mean(v))
    pd.set_option("display.width", 200)
    for L in (60.0, 180.0):
        o = out.loc[L].copy()
        o["nd_roll10"] = o["nd-v2rb"].rolling(10, min_periods=1).sum()
        o["v2rs_roll10"] = o["v2rs-v2rb"].rolling(10, min_periods=1).sum()
        o["bias"] = b.reindex(o.index)
        o["DA-Dhat"] = pd.Series(err).reindex(o.index)
        print(f"\n== {L:g} MW (EUR; bias = v2rd limit shift; DA-Dhat = realised mean of the day)")
        print((o / [1, 1, 1, 1, 1, 1000 / 1000, 1]).round(0).astype("Int64").to_string() if False else o.round(1).to_string())
        for name, idx in (("early", o.index < "2025-03-01"), ("late", o.index >= "2025-03-01"), ("all", slice(None))):
            for c in ("nd-v2rb", "v2rs-v2rb"):
                s = o.loc[idx, c]
                print(f"{name:5} {c:10} n={len(s):2} sum={s.sum():10.0f} mean={s.mean():8.0f} t={s.mean() / s.std() * np.sqrt(len(s)):5.2f}"
                      f" median={s.median():8.0f} win%={(s > 0).mean() * 100:3.0f}")
        bb = o["bias"]
        print("corr(nd-v2rb, bias)", round(o["nd-v2rb"].corr(bb), 2), " corr(nd-v2rb, DA-Dhat)", round(o["nd-v2rb"].corr(o["DA-Dhat"]), 2),
              " corr(bias, DA-Dhat)", round(bb.corr(o["DA-Dhat"]), 2))


if __name__ == "__main__":
    main()
