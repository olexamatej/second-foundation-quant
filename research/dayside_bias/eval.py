"""Pre-registered level-tilt overlays B0..B4 (README) on Ŝ: walk-forward tilts, history re-clear + fixed-price proxy, live re-clear.
Read-only, no API.
  nice -n 19 .venv/bin/python research/dayside_bias/eval.py   # -> data/dayside_bias/{tilts,hist,live}.parquet
"""
from __future__ import annotations

import glob, json, sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "research/sf_mayjun"))
import cf  # noqa: E402
from cf import sh, ld  # noqa: E402
from bot import backtest as bk, strategy_v2rs as rs  # noqa: E402
from bot._v1_backtest import load_curves  # noqa: E402
from bot._v2_backtest import clear_book as clear_hist  # noqa: E402
from evaluate import clear_book as clear_live, remove  # noqa: E402

OUT = ROOT / "data/dayside_bias"
V = ("base", "B0const", "B1dhat3", "B2nl3", "B3hour4", "B4short2")
K, CAP, N = 0.0195, 60.0, 10
WIN, MIN_DAYS, CLIP = 365, 60, 5.0
BLK = np.array([0] * 9 + [1] * 7 + [2] * 4 + [3] * 4)  # hour -> block 06-08 / 09-15 / 16-19 / 20-23 (00-05 unused)


def tilts(A: pd.DataFrame) -> pd.DataFrame:
    """Per hour row of A: tilt per variant from residuals of days [D−366, D−2], hours 06–23, gate-legal (asserted)."""
    A = A.sort_values("t", ignore_index=True)
    T = A[(A.t.dt.hour >= 6) & A.r.notna()]
    out = {v: np.zeros(len(A)) for v in V[1:]}
    out["B4short2"][:] = -2.0
    for day, idx in A.groupby("day").groups.items():
        lo, hi = day - pd.Timedelta(days=WIN + 1), day - pd.Timedelta(days=1)
        tr = T[(T.day >= lo) & (T.day < hi)]
        if tr.day.nunique() < MIN_DAYS:
            continue
        assert tr.t.max() + pd.Timedelta(hours=1) <= sh.gate_of(day)  # every training product ended before D−1 12:00
        g = A.loc[idx]
        out["B0const"][idx] = np.clip(tr.r.mean(), -CLIP, CLIP)
        for v, c in (("B1dhat3", "dhat"), ("B2nl3", "netload")):
            q = np.nanquantile(tr[c], [1 / 3, 2 / 3])
            bt, bg = np.searchsorted(q, tr[c].to_numpy()), np.searchsorted(q, g[c].to_numpy())
            m = pd.Series(tr.r.to_numpy()).groupby(bt).mean()
            out[v][idx] = np.clip(m.reindex(bg).fillna(0.0).to_numpy(), -CLIP, CLIP)
        m = pd.Series(tr.r.to_numpy()).groupby(BLK[tr.t.dt.hour.to_numpy()]).mean()
        out["B3hour4"][idx] = np.clip(m.reindex(BLK[g.t.dt.hour.to_numpy()]).fillna(0.0).to_numpy(), -CLIP, CLIP)
    for v in V[1:]:
        A[v] = out[v]
    return A


def book(s, ref, hi):
    if not np.isfinite(s) or s == 0:
        return []
    return rs.ladder(s, ref, CAP, N, -500.0, hi)


# ---------------- history ----------------
_G: dict = {}


def _init(px, curves):
    _G.update(px=px, curves=curves)


def run_hist(item):
    day, g = item
    px, curves = _G["px"], _G["curves"]
    out = {"day": str(day.date())}
    for v in V:
        out[v] = out[v + "_fp"] = 0.0
    for r in g.itertuples(index=False):
        t = r.t
        if t.hour < 6 or t not in curves or t not in px.index or not np.isfinite(px.at[t, "realised"]):
            continue
        rl, da = px.at[t, "realised"], px.at[t, "da"]
        for v in V:
            s = r.S + (0.0 if v == "base" else getattr(r, v))
            ob = book(s, r.ref, 4000.0)
            if not ob:
                continue
            base, p, fills = clear_hist(*curves[t], ob)
            net = sum(f if sd == "buy" else -f for (sd, _, _), f in zip(ob, fills))
            out[v] += net * (rl - K * net - (da + (p - base)))
            nfp = sum((mw if lim >= da else 0.0) if sd == "buy" else (-mw if lim <= da else 0.0) for sd, lim, mw in ob)
            out[v + "_fp"] += nfp * (rl - da) - K * nfp * nfp
    return out


def hist_eval(A):
    H = A[A.era == "hist"]
    archive = bk.newest_archive(bk.DEFAULT_HISTORY)
    px = bk.load_prices(archive).set_index("delivery_utc")[["realised", "da"]]
    curves = load_curves(archive)
    ts = set(H.t)
    curves = {t: c for t, c in curves.items() if t in ts}
    with Pool(6, initializer=_init, initargs=(px, curves)) as pool:
        res = pool.map(run_hist, list(H.groupby("day", sort=True)), chunksize=10)
    return pd.DataFrame(res)


# ---------------- live ----------------
def krejzac_net() -> dict:
    out = {}
    for f in glob.glob(str(ROOT / "data/krejzac/days/*.json")):
        d = json.loads(Path(f).read_text())
        for h in d["hours"]:
            out[(d["day"], int(h["hour_utc"]))] = float(h.get("our_net_mwh") or 0.0)
    return out


def live_eval(A):
    L = A[A.era == "live"]
    _, mk, _ = ld.round_data()
    lo26, kn = cf.live_orders26(), krejzac_net()
    L26 = json.loads((ROOT / "data/sf_shadow/limits.json").read_text())
    rows = []
    for day, g in L.groupby("day", sort=True):
        ds = str(day.date())
        cv = cf.curves(ds)
        if cv is None or g.spread.isna().any():
            continue
        lim = {**cf.DEF26, **{k: v for k, v in L26.get(ds, {}).items() if k in cf.DEF26}}
        cap_b, cap_s = float(lim["max_buy_mw_per_product"]), float(lim["max_sell_mw_per_product"])
        out = {"day": ds, "src": "orders" if any((ds, h) in lo26 for h in range(24)) else "krejzac"}
        for v in V:
            out[v] = 0.0
        for r in g.itertuples(index=False):
            t, h = r.t, r.t.hour
            if h in sh.NIGHT_OFF_UTC or t not in cv or t not in mk:
                continue
            if (ds, h) in lo26:
                lv = lo26[(ds, h)]
                rm, net_live = [(sd, p, mw) for sd, p, mw, _ in lv], sum(f if sd == "buy" else -f for sd, _, _, f in lv)
            else:
                q = kn.get((ds, h), 0.0)
                rm, net_live = ([("buy", np.inf, q)] if q > 0 else [("sell", -np.inf, -q)] if q < 0 else []), q
            c0 = remove(cv[t], rm)
            settle = float(mk[t]["settlement_price_eur_mwh"])
            for v in V:
                s = r.S + (0.0 if v == "base" else getattr(r, v))
                if not np.isfinite(s) or s == 0:
                    continue
                ob = rs.ladder(s, r.ref, cap_b if s > 0 else cap_s, int(lim["max_orders_per_side_per_product"]),
                               float(lim["price_floor_eur_mwh"]), float(lim["price_cap_eur_mwh"]))
                da, fills = clear_live(c0, ob)
                net = sum(f if sd == "buy" else -f for (sd, _, _), f in zip(ob, fills))
                out[v] += net * (settle + K * net_live - K * net - da)
        rows.append(out)
    return pd.DataFrame(rows)


def main():
    A = pd.read_parquet(OUT / "panel.parquet")
    A = tilts(A)
    A.to_parquet(OUT / "tilts.parquet")
    print("tilts (06-23) mean/sd by era:\n", A[A.t.dt.hour >= 6].groupby("era")[list(V[1:])].agg(["mean", "std"]).round(2).T, flush=True)
    live_eval(A).to_parquet(OUT / "live.parquet")
    print("live done", flush=True)
    hist_eval(A).to_parquet(OUT / "hist.parquet")
    print("hist done", flush=True)


if __name__ == "__main__":
    main()
