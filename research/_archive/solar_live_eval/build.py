"""Stage 1: rebuild the live v2rs inputs per live day (2025-01-29..05-12) with and without the solar adjustment.

Read-only, no API. Inputs (not committed): research/scripts/live_impact/cache/data_*.json, cache_feeds/*, and the
live snapshot in $SF_SNAP (default /tmp/sfx/snapI: v2rb_shat.jsonl, v2rd_dhat.jsonl). The brief is built like
research/thermal_feeds/live.py (which matched the live Ŝ_v2r to 0.000 €/MWh).

Per hour: s_v2r (= live Ŝ_v2r), adj (solar_geometry, deterministic), drift (core_b.shift, K = 0.5, over the LIVE Ŝ store
from 2025-03-20 on, else over the rebuilt store), d_hat, bias b (v2rd.bias over the live D̂ store, rebuilt D̂ where the
store has no row). OFF Ŝ = s_v2r + drift; ON Ŝ = OFF + adj. Limit offset = d_hat + b. Output: out/hours.parquet.

  .venv/bin/python research/solar_live_eval/build.py
"""
from __future__ import annotations

import glob, json, os, sys, tempfile
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
os.environ["SF_V2RD_DHAT"] = tempfile.mkstemp(suffix="_dhat.jsonl")[1]
os.environ["SF_V2RB_SHAT"] = tempfile.mkstemp(suffix="_shat.jsonl")[1]
os.environ.pop("SF_V2RB_K", None)

from bot import _v1_core as v1, _v2_core as core, _v2rb_core as core_b, strategy_v2 as v2, strategy_v2r as v2r  # noqa
from bot import strategy_v2rb as v2rb, strategy_v2rd as v2rd  # noqa: E402

C = ROOT / "research/scripts/live_impact/cache"
CF = ROOT / "research/scripts/live_impact/cache_feeds"
OUT = Path(__file__).resolve().parent / "out"
SNAP = Path(os.environ.get("SF_SNAP", "/tmp/sfx/snapI"))
LIVE_STORE_FROM = pd.Timestamp("2025-03-20", tz="UTC")  # live Ŝ store starts 03-15; +MIN_DAYS


def load_live():
    outlook, market = {}, {}
    for f in sorted(glob.glob(str(C / "data_*.json"))):
        d = json.loads(Path(f).read_text())
        for r in d.get("outlook", []):
            outlook[r["delivery_utc"]] = r
        for r in d.get("market", []):
            if r.get("realised_available") and r.get("settlement_price_eur_mwh") is not None:
                market[pd.Timestamp(r["delivery_start"])] = r
    return outlook, market


def jsonl_series(path: Path, col: str) -> pd.Series:
    r = pd.read_json(path, lines=True)
    r["delivery_utc"] = pd.to_datetime(r["delivery_utc"], utc=True)
    return r.drop_duplicates("delivery_utc", keep="last").set_index("delivery_utc")[col].astype(float)


def main():
    assert v2rb.K == 0.5, v2rb.K
    outlook, market = load_live()
    hist = v1.history_spreads()
    live_sp = pd.DataFrame([{"delivery_utc": t, "spread": r["settlement_price_eur_mwh"] - r["day_ahead_price_eur_mwh"],
                             "da": r["day_ahead_price_eur_mwh"]} for t, r in market.items()])
    sp = pd.concat([hist, live_sp], ignore_index=True).drop_duplicates("delivery_utc", keep="last") \
        .sort_values("delivery_utc", ignore_index=True)
    live_store = jsonl_series(SNAP / "v2rb_shat.jsonl", "s_hat")
    live_dhat = jsonl_series(SNAP / "v2rd_dhat.jsonl", "d_hat").to_dict()
    rebuilt_store, rebuilt_dhat, rows = {}, {}, []
    for ds in sorted({p[:10] for p in outlook}):
        D = pd.Timestamp(ds, tz="UTC")
        prods = [str(D + pd.Timedelta(hours=h)) for h in range(24)]
        fpath = CF / f"forecasts_{ds}.json"
        if not fpath.exists() or not all(p in outlook for p in prods):
            continue
        nt = {}
        for dd in (D - pd.Timedelta(days=1), D):
            p = CF / f"notices_{dd.date()}.json"
            if p.exists():
                for r in json.loads(p.read_text())["rows"]:
                    nt[(r["event_id"], r["version"])] = r
        brief = {"products": prods, "outlook": [outlook[p] for p in prods], "delivery_day": ds,
                 "simulated_gate_at": str(D - pd.Timedelta(hours=12)),
                 "_forecasts": json.loads(fpath.read_text())["rows"], "_notices": list(nt.values())}
        gate = D - pd.Timedelta(hours=12)
        known = sp[sp["delivery_utc"] < gate]
        pred = v2r.predict(brief, known, physical_solar=True)
        if pred is None:
            print(ds, "no prediction"); continue
        t = pd.to_datetime(pred["delivery_utc"], utc=True)
        rebuilt_store.update(zip(t, pred["s_hat"].astype(float)))
        store = live_store if D >= LIVE_STORE_FROM else pd.Series(rebuilt_store).sort_index()
        drift = core_b.shift(known, store, D, v2rb.K, v2rb.HALF_LIFE, v2rb.MIN_DAYS, v2rb.CAP) or 0.0
        dh = {**rebuilt_dhat, **live_dhat}
        b, n = v2rd.bias(known, gate, dh)
        if n < v2rd.MIN_HOURS or not np.isfinite(b) or abs(b) > v2rd.MAX_ABS_BIAS:
            b = 0.0
        rebuilt_dhat.update(zip(t, pred["d_hat"].astype(float)))
        rows.append(pd.DataFrame({"delivery_utc": t.to_numpy(), "day": ds, "hour": t.dt.hour.to_numpy(),
                                  "s_v2r": pred["s_hat"].to_numpy(), "adj": pred["solar_adjustment"].to_numpy(),
                                  "drift": drift, "d_hat": pred["d_hat"].to_numpy(), "bias": b, "bias_n": n}))
        print(ds, f"drift {drift:+.2f} bias {b:+.2f} (n={n}) adj {pred['solar_adjustment'].min():+.1f}..{pred['solar_adjustment'].max():+.1f}", flush=True)
    L = pd.concat(rows, ignore_index=True)
    L["s_off"] = L["s_v2r"] + L["drift"]
    L["s_on"] = L["s_off"] + L["adj"]
    m = L.merge(live_store.rename("s_live").reset_index(), on="delivery_utc")
    print(f"rebuilt vs live Ŝ_v2r: n={len(m)} max|Δ|={np.abs(m.s_v2r - m.s_live).max():.4f}")
    OUT.mkdir(exist_ok=True)
    L.to_parquet(OUT / "hours.parquet")


if __name__ == "__main__":
    main()
