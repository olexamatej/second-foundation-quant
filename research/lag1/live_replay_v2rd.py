"""Leak-free live replay of v2 / v2r / v2rd on the live days (runs/live/pnl.jsonl). Read-only; no API.

research/lag1/live_replay.py leaks on the days without a saved brief: it sets D̂ = same-day DA + b (side and size
then use the day's own DA) and b is the mean D̂ − DA of 01-24..26, used also on the days before. Here:

  * D̂ is used only where it is exactly known: the saved-brief days (runs/diag_d, v2.predict on gate spreads) and
    hours where v2's live order was below the cap (n = 1, unsaturated: |Ŝ| = 2K·mw, so D̂ = price − sgn·K·mw).
  * bias for day D = mean(DA − D̂) over those exact hours with gate − 7 d ≤ t, t + 1 h ≤ gate (v2rd's rule),
    needing ≥ 12 hours, else v2rd = v2r. `v2rd_stale` also accepts exact hours older than 7 days (closest
    stand-in for the live cache, which would hold every day's D̂).
  * saved-brief days: exact books (strategy_v2r.decide, strategy_v2rd.book). Other days: v2's live side and MW,
    limit R̂ + Δ − sgn·K·mw (v2r) and that + bias (v2rd); Δ's possible side flips are ignored there.
Fill iff limit crosses the live DA; PnL = net·(realised₀ − K·net − DA), realised₀ removes our live impact.

  nice -n 19 .venv/bin/python research/lag1/live_replay_v2rd.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "research" / "lag1"))

from bot import _v1_core as v1  # noqa: E402
from bot import _v2_core as core  # noqa: E402
from bot import _v2r_core as core_r  # noqa: E402
from bot import strategy_v2 as v2  # noqa: E402
from bot import strategy_v2r as v2r  # noqa: E402
from bot import strategy_v2rd as v2rd  # noqa: E402
from live_replay import exact_brief, gate_spreads, live_rounds, live_spreads  # noqa: E402

K = v2.K_REAL


def pnl(side: float, mw: float, limit: float, da: float, real0: float) -> tuple[float, bool]:
    f = (limit >= da) if side > 0 else (limit <= da)
    net = mw * side if f else 0.0
    return net * (real0 - K * net - da), bool(f)


def main() -> None:
    rounds = live_rounds()
    all_sp = pd.concat([v1.history_spreads(), live_spreads(rounds)], ignore_index=True)
    all_sp = all_sp.drop_duplicates("delivery_utc", keep="last").sort_values("delivery_utc", ignore_index=True)
    t_end = int(core.training_arrays()["t"].max()) + 1
    model = core_r.fitted(t_end, True, v2.LAM)
    # exact D̂ per hour (delivery_utc -> D̂) and exact v2r predictions on saved-brief days
    exact_dhat: dict[pd.Timestamp, float] = {}
    preds = {}
    for day, r in rounds.items():
        b = exact_brief(day)
        if b is not None:
            pr = v2r.predict(b, gate_spreads(all_sp, day))
            preds[day] = (b, pr)
            exact_dhat.update(zip(pd.to_datetime(pr["delivery_utc"], utc=True), pr["d_hat"].astype(float)))
            continue
        for h in r["hours"]:
            if h.get("mw") and h["mw"] < 19.999 and h.get("side"):
                sg = 1.0 if h["side"] == "buy" else -1.0
                exact_dhat[pd.Timestamp(f"{day} {h['hour']}:00", tz="UTC")] = h["price"] - sg * K * h["mw"]
    da_of = {pd.Timestamp(f"{d} {h['hour']}:00", tz="UTC"): h["da"] for d, r in rounds.items() for h in r["hours"]
             if h.get("da") is not None}
    rows, diag = [], []
    for day, r in rounds.items():
        if r.get("strategy") != "v2" or len(r["hours"]) < 24:
            continue
        gate = pd.Timestamp(day, tz="UTC") - pd.Timedelta(hours=12)
        sp = gate_spreads(all_sp, day)
        sp_da = sp.assign(da=sp["delivery_utc"].map(da_of))
        b7, n7 = v2rd.bias(sp_da, gate, exact_dhat)
        bs, ns = np.nan, 0
        past = [(t, d) for t, d in exact_dhat.items() if t + pd.Timedelta(hours=1) <= gate and t in da_of]
        past = sorted(past)[-168:]
        if len(past) >= 12:
            bs, ns = float(np.mean([da_of[t] - d for t, d in past])), len(past)
        y12 = core_r.lag1_features(sp, pd.Series([pd.Timestamp(day, tz="UTC")]))["recent_y12"].iloc[0]
        delta = float(core_r.overlay(model, np.array([[y12]]))[0]) if np.isfinite(y12) else 0.0
        bias7 = b7 if n7 >= v2rd.MIN_HOURS else 0.0
        biasS = bs if ns >= v2rd.MIN_HOURS else 0.0
        diag.append({"day": day, "exact": day in preds, "bias7": round(b7, 1) if n7 else np.nan, "n7": n7,
                     "bias_stale": round(bs, 1) if ns else np.nan, "n_stale": ns, "delta": round(delta, 1)})
        if day in preds:
            b, pr = preds[day]
            books = {"v2r": v2r.decide(b, sp), "v2rd": v2rd.book(b, pr, bias7), "v2rd_stale": v2rd.book(b, pr, biasS)}
            by = {k: {pd.Timestamp(o["delivery_utc"]).hour: o for o in v} for k, v in books.items()}
        for h in r["hours"]:
            if h.get("realised") is None or h.get("da") is None:
                continue
            hr = int(h["hour"])
            sg2 = 1.0 if h["side"] == "buy" else -1.0
            r_hat = h["price"] + sg2 * K * h["mw"]
            real0 = h["realised"] + K * (h["filled"] or 0.0) * sg2
            row = {"day": day, "hour": hr, "exact": day in preds, "side_v2": h["side"], "pnl_v2_live": h["pnl"]}
            row["pnl_v2"], row["filled_v2"] = pnl(sg2, h["mw"], h["price"], h["da"], real0)
            for name, shift in (("v2r", 0.0), ("v2rd", bias7), ("v2rd_stale", biasS)):
                if day in preds:
                    o = by[name].get(hr)
                    if o is None:
                        row[f"pnl_{name}"], row[f"filled_{name}"], row[f"sell_{name}"] = 0.0, False, False
                        continue
                    sg, mw, lim = (1.0 if o["side"] == "buy" else -1.0), o["volume_mw"], o["price_eur_mwh"]
                else:
                    sg, mw, lim = sg2, h["mw"], r_hat + delta + shift - sg2 * K * h["mw"]
                row[f"pnl_{name}"], row[f"filled_{name}"] = pnl(sg, mw, lim, h["da"], real0)
                row[f"sell_{name}"] = sg < 0
            rows.append(row)
    d = pd.DataFrame(rows)
    pd.set_option("display.width", 220)
    print(pd.DataFrame(diag).to_string(index=False))
    t = d.groupby("day").agg(exact=("exact", "first"), v2_live=("pnl_v2_live", "sum"), v2=("pnl_v2", "sum"),
                             v2r=("pnl_v2r", "sum"), v2rd=("pnl_v2rd", "sum"), v2rd_stale=("pnl_v2rd_stale", "sum"))
    print(t.round(0).to_string())
    print("\nsum:", t[["v2_live", "v2", "v2r", "v2rd", "v2rd_stale"]].sum().round(0).to_dict())
    for k in ("v2rd", "v2rd_stale"):
        x = t[k] - t["v2r"]
        print(f"{k} − v2r daily: sum {x.sum():+.0f}, t {x.mean() / x.std(ddof=1) * np.sqrt(len(x)):+.2f}, "
              f"days better/worse {(x > 0).sum()}/{(x < 0).sum()}")
    sells = d["side_v2"] == "sell"
    for k in ("v2", "v2r", "v2rd", "v2rd_stale"):
        print(f"fill rate {k}: all {d[f'filled_{k}'].mean():.2f}  v2-sell hours {d.loc[sells, f'filled_{k}'].mean():.2f}")
    ex = pd.Series({t: da_of[t] - v for t, v in exact_dhat.items() if t in da_of})
    print("\nexact DA − D̂ by week:", ex.groupby(ex.index.to_period("W")).agg(["mean", "count"]).round(1).to_dict("index"))
    d.to_parquet(ROOT / "research/lag1/out/live_replay_v2rd.parquet")


if __name__ == "__main__":
    main()
