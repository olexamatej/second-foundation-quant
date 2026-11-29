"""dayside2_size step 1: per-day base and half-size books (see README.md, pre-registered).

  .venv/bin/python research/dayside2_size/run.py live   # re-clear live 2025-03..2026-07 -> data/dayside2_size/live.parquet
  .venv/bin/python research/dayside2_size/run.py hist   # fixed-price proxy archive 2023 -> data/dayside2_size/hist.parquet
Adapted from research/dayside_commit/run.py (same Panel Ŝ', ladder, re-clear). Half = same tranches, MW x 0.5.
Read-only, no API.
"""
from __future__ import annotations

import json, sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "research/sf_mayjun"))
import cf  # noqa: E402
from cf import sh, ld, rs, rd  # noqa: E402

OUT = ROOT / "data/dayside2_size"
T = np.arange(6, 24)
VARS = ("base", "half")
KS = cf.KS


def rule(S: np.ndarray) -> dict:
    """Base Ŝ' with night off; input is only the day's 24 gate Ŝ' values."""
    S = np.asarray(S, float).copy()
    assert S.shape == (24,)
    m = float(np.nanmean(S[T]))
    S[:6] = 0.0
    return {"base": S, "half": S, "_m": m}


def live() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    F26 = pd.read_parquet(ROOT / "data/sf_shadow/feats.parquet")
    F25 = cf.feats25()
    F = pd.concat([F25[F25.index < F26.index.min()], F26]).sort_index()
    F = F[~F.index.duplicated(keep="last")]
    sp_s = sh.realised_spreads()
    P = sh.Panel(F, sp_s)
    sp = sh.all_spreads()
    _, mk, _ = ld.round_data()
    L26 = json.loads((ROOT / "data/sf_shadow/limits.json").read_text())
    lo26, kn = cf.live_orders26(), cf.krejzac_net()
    rows = []
    for day in P.days:
        ds = str(day.date())
        if not ("2025-03-01" <= ds <= "2026-07-16"):
            continue
        cv = cf.curves(ds)
        hrs = [day + pd.Timedelta(hours=h) for h in range(24)]
        if cv is None or not sp_s.reindex(hrs).notna().all():
            continue
        f = P.F[P.F.index.floor("D") == day]
        if len(f) != 24:
            continue
        gate = sh.gate_of(day)
        sh.masked(sp, day)  # asserts spreads used by the model end before the gate
        assert P.spdf[P.spdf.delivery_utc < gate].delivery_utc.max() < gate
        S = P.S(day).to_numpy()
        if not np.isfinite(S).all():
            continue
        dhat = P.F.d_hat[P.F.index < day].to_dict()
        bias, nb = rd.bias(sh.known_da(day), gate, dhat)
        if nb < rd.MIN_HOURS or not np.isfinite(bias) or abs(bias) > rd.MAX_ABS_BIAS:
            bias = 0.0
        lim = {**cf.DEF26, **{k: v for k, v in L26.get(ds, {}).items() if k in cf.DEF26}} if ds >= "2026" else cf.DEF26
        cap = 60.0
        n, lo, hi = int(lim["max_orders_per_side_per_product"]), float(lim["price_floor_eur_mwh"]), float(lim["price_cap_eur_mwh"])
        R = rule(S)
        bk = {"base": {}, "half": {}}
        for h in T:
            s = R["base"][h]
            if np.isfinite(s) and s != 0:
                lad = rs.ladder(s, float(f.d_hat.iloc[h] + bias), cap, n, lo, hi)
                bk["base"][h] = lad
                bk["half"][h] = [(sd, p, 0.5 * mw) for sd, p, mw in lad]
        if ds >= "2026":
            def live_fn(h, ds=ds):
                lv = lo26.get((ds, h), [])
                return [(sd, p, mw) for sd, p, mw, _ in lv], sum(f_ if sd == "buy" else -f_ for sd, _, _, f_ in lv)
        else:
            def live_fn(h, ds=ds):
                q = kn.get((ds, h), 0.0)
                return ([("buy", np.inf, q)] if q > 0 else [("sell", -np.inf, -q)] if q < 0 else []), q
        res = cf.reclear(bk, cv, mk, day, live_fn)
        spr = sp_s.reindex(hrs).to_numpy()
        row = {"day": ds, "m": R["_m"], "S": S.tolist(), "spread": spr.tolist()}
        for v in VARS:
            for K in KS:
                row[f"{v}@{K}"] = float(res[v][K].sum())
            row[f"{v}@h"] = res[v][0.0195].tolist()
        rows.append(row)
        print(ds, round(R["_m"], 1), {v: round(row[f"{v}@0.0195"]) for v in VARS}, flush=True)
    pd.DataFrame(rows).to_parquet(OUT / "live.parquet")


def hist(K: float = 0.0195) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    H = pd.read_parquet(ROOT / "research/overlay/hist_shat.parquet").set_index("delivery_utc")
    H = H[(H.index >= "2023-01-01")].dropna(subset=["s_hat", "spread"])
    rows = []
    for day, g in H.groupby(H.index.floor("D")):
        if len(g) != 24:
            continue
        S, spr = g.s_hat.to_numpy(), g.spread.to_numpy()
        R = rule(S)
        row = {"day": str(day.date()), "m": R["_m"], "S": S.tolist(), "spread": spr.tolist()}
        for v in VARS:
            q = np.clip(R["base"] / (2 * cf.sh.K_REAL), -60, 60) * (0.5 if v == "half" else 1.0)
            ph = q * (spr - K * q)
            row[f"{v}@{K}"] = float(ph.sum())
            row[f"{v}@0.0"] = float((q * spr).sum())
            row[f"{v}@h"] = ph.tolist()
        rows.append(row)
    pd.DataFrame(rows).to_parquet(OUT / "hist.parquet")



if __name__ == "__main__":
    {"live": live, "hist": hist}[sys.argv[1]]()
