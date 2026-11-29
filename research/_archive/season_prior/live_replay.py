"""Live replay 2025 of the seasonal prior on the live bot's own stores (read-only copies from the VM; no API).

Inputs (runs/research/season_prior/vm/, `ssh sf-vm cat` of runs/live/*): v2rb_shat.jsonl (Ŝ_v2r per hour as the live
bot recorded it), v2rd_dhat.jsonl (D̂), pnl.jsonl (DA, realised, our fills). Seed: research/drift_fix/shat_v2r_live.parquet.

Per live day D (gate D−1 12:00 UTC; spreads known = archive + live hours ended by the gate):
  base   s = Ŝ_v2r + shift(store),             d = D̂ + v2rd bias (7 d mean DA − D̂, ≥ 12 h)
  prior  s = Ŝ_v2r + prior + shift(store+prior), d = D̂ + bias (+ DA shape for _da)
shift = _v2rb_core.shift(k 0.5, hl 10, min 5, cap 15). Prior coefficients frozen on the whole archive (2023–2024),
as the live strategy would use them. Book agg20_0.5 (= v2rs), 10 orders; fills/PnL as research/sizing/live_replay.py
(own live impact removed: DA₀ = DA − KDA·own, realised₀ = realised + KREAL·own). Not modelled: solar adjustment, fuel.

  nice -n 19 .venv/bin/python research/season_prior/live_replay.py
"""
from __future__ import annotations

import glob
import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
VM = ROOT / "runs/research/season_prior/vm"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "research/sizing"))
os.environ["SF_V2RB_SHAT"] = str(VM / "v2rb_shat.jsonl")

from evaluate import sizer  # noqa: E402
from research.season_prior import prior as P  # noqa: E402

KREAL, KDA = 0.0195, 0.0087


def frozen_prior(K: int, hourly: bool):
    from bot import _v2_core as core
    a = core.training_arrays()
    c, *_ = np.linalg.lstsq(np.column_stack([np.ones(len(a["E"])), a["E"]]), a["s"], rcond=None)
    h = pd.read_parquet(ROOT / "runs/research/season_prior/hist.parquet").set_index("delivery_utc").dropna(subset=["e_load"])
    if hourly:
        coef = P.fit_hourly(pd.DatetimeIndex(h.index), h["e_load"].to_numpy(), K)
        return lambda t: c[3] * P.apply_hourly(coef, pd.DatetimeIndex(t))
    g = h["e_load"].groupby(h.index.floor("D")).mean()
    coef = P.fit_daily(pd.DatetimeIndex(g.index), g.to_numpy(), K)
    return lambda t: c[3] * P.apply_daily(coef, pd.DatetimeIndex(t))


def frozen_da_shape():
    """Hour × [sin, cos] fit of DA − D̂ − bias on the recorded walk-forward (research/sizing v2rb rec, 2023-07..2024-12)."""
    rec = pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(str(ROOT / "runs/research/sizing/v2rb/rec_*.parquet")))])
    rec = rec.drop_duplicates("delivery_utc")
    h = pd.read_parquet(ROOT / "runs/research/season_prior/hist.parquet").set_index("delivery_utc")
    t = pd.DatetimeIndex(rec["delivery_utc"])
    r = h["da"].reindex(t).to_numpy() - rec["d_hat"].to_numpy() - rec["shift"].to_numpy()
    ok = np.isfinite(r)
    coef = P.fit_hourly(t[ok], r[ok], 1)
    return lambda tt: P.apply_hourly(coef, pd.DatetimeIndex(tt))


def last_rows(path: Path, key: str) -> pd.Series:
    d = {}
    for line in path.read_text().splitlines():
        try:
            r = json.loads(line)
            d[pd.Timestamp(r["delivery_utc"]).tz_convert("UTC")] = float(r[key])
        except Exception:
            continue
    return pd.Series(d).sort_index()


def main() -> None:
    from bot import _v1_core as v1
    from bot import _v2rb_core as cb
    store = cb.store()
    dhat = last_rows(VM / "v2rd_dhat.jsonl", "d_hat")
    rounds = {}
    for line in (VM / "pnl.jsonl").read_text().splitlines():
        r = json.loads(line)
        if r.get("voided_by") is None:
            rounds[r["day"]] = r
    live = []
    for d, r in rounds.items():
        for h in r["hours"]:
            if h.get("realised") is not None and h.get("da") is not None:
                own = (h["filled"] or 0.0) * (1.0 if h["side"] == "buy" else -1.0)
                live.append((pd.Timestamp(f"{d} {h['hour']}:00", tz="UTC"), h["realised"] - h["da"], h["da"], h["realised"], own))
    L = pd.DataFrame(live, columns=["delivery_utc", "spread", "da", "realised", "own"]).drop_duplicates("delivery_utc", keep="last")
    sp = pd.concat([v1.history_spreads(), L[["delivery_utc", "spread"]]]).drop_duplicates("delivery_utc", keep="last")
    sp = sp.sort_values("delivery_utc", ignore_index=True)
    da_of = L.set_index("delivery_utc")["da"]
    priors = {"L1": frozen_prior(1, False), "L2": frozen_prior(2, False), "L1h": frozen_prior(1, True)}
    da_shape = frozen_da_shape()
    variants = {"base": (None, False), "L1": ("L1", False), "L2": ("L2", False), "L1h": ("L1h", False),
                "L2_da": ("L2", True), "L1_da": ("L1", True)}
    book = sizer("agg20_0.5")
    Lt = L.set_index("delivery_utc")
    rows = []
    for d in sorted(rounds):
        day = pd.Timestamp(d, tz="UTC")
        t = day + pd.to_timedelta(np.arange(24), unit="h")
        if not all(x in store.index and x in dhat.index and x in Lt.index for x in t):
            continue
        gate = day - pd.Timedelta(hours=12)
        gs = sp[sp["delivery_utc"] + pd.Timedelta(hours=1) <= gate]
        past = [x for x in dhat.index if gate - pd.Timedelta(days=7) <= x and x + pd.Timedelta(hours=1) <= gate and x in da_of.index]
        bias = float(np.mean([da_of[x] - dhat[x] for x in past])) if len(past) >= 12 else 0.0
        for v, (pk, use_da) in variants.items():
            if pk is None:
                pr, st = np.zeros(24), store
            else:
                pr = priors[pk](t)
                st = store + pd.Series(priors[pk](store.index), index=store.index)
            sh = cb.shift(gs, st, day, 0.5, 10.0, 5, 15.0) or 0.0
            s = store.reindex(t).to_numpy() + pr + sh
            dh = dhat.reindex(t).to_numpy() + bias + (da_shape(t) if use_da else 0.0)
            for i, x in enumerate(t):
                row = Lt.loc[x]
                real0, da0 = row["realised"] + KREAL * row["own"], row["da"] - KDA * row["own"]
                for lim_mw in (60.0, 180.0):
                    ob = sorted(book(s[i], dh[i], lim_mw, 10, -500.0, 4000.0), key=lambda o: -o[1] if o[0] == "buy" else o[1])
                    net = 0.0
                    for side, lim, vol in ob:
                        sg = 1.0 if side == "buy" else -1.0
                        if (lim >= da0 + KDA * (net + sg * vol)) if sg > 0 else (lim <= da0 + KDA * (net + sg * vol)):
                            net += sg * vol
                        else:
                            break
                    rows.append({"day": d, "hour": x.hour, "variant": v, "limit": lim_mw, "net": net, "shift": sh,
                                 "prior": pr[i], "pnl": net * (real0 - KREAL * net - (da0 + KDA * net))})
    R = pd.DataFrame(rows)
    out = ROOT / "runs/research/season_prior/live"
    out.mkdir(parents=True, exist_ok=True)
    R.to_parquet(out / "hourly.parquet")
    D = R.groupby(["variant", "limit", "day"])["pnl"].sum().reset_index()
    print(f"{D.day.nunique()} live days {D.day.min()}..{D.day.max()}")
    for lim_mw in (60.0, 180.0):
        base = D[(D.variant == "base") & (D.limit == lim_mw)].set_index("day")["pnl"]
        for v in variants:
            x = D[(D.variant == v) & (D.limit == lim_mw)].set_index("day")["pnl"]
            dd = x - base
            c = x.cumsum()
            t_ = dd.mean() / dd.std() * np.sqrt(len(dd)) if dd.std() > 0 else 0.0
            half = dd.groupby(pd.to_datetime(dd.index).to_period("M")).sum().round(-2).astype(int).to_dict()
            print(json.dumps({"variant": v, "limit": lim_mw, "total": round(x.sum()), "maxdd": round(float((c - c.cummax()).min())),
                              "worst": round(x.min()), "Δ/day": round(dd.mean()), "t": round(float(t_), 2),
                              "Δ_month": {str(k): v_ for k, v_ in half.items()}}))


if __name__ == "__main__":
    main()
