"""A5: position shape, not direction. Same recorded Ŝ (research/sizing rec), day-level books, gate-engine settlement
(bot._v2_backtest.clear_book on the zero-team DA curves + realised self-impact −K·net), 550 d, 60 MW / 10 orders.

Variants (day_book(name, S, D, cap, n) -> list of per-hour order lists; S = 24 Ŝ, D = 24 reference prices d̂+shift):
  A         live v2rs (sf60_fills books.A)
  DAY       (a) side = sign(ΣŜ) every hour, full cap, market (buy @4000 / sell @−500), 10 × cap/10
  DAYLIM    (a+c) DAY side, buy @4000, sell limit @ D−8 (aLLMonds style)
  DB<T>     (b) own sign if |Ŝ_h| ≥ T else sign(ΣŜ), full cap, market
  OWN       own hourly sign, full cap, market  (shape-only control: size/limits → flat full)
  LIM       (c) A's side and q, but buy @4000 and sell @ D−8 (single price, n tranches)
  TOP<k>    (d) top-k |Ŝ| hours: own sign, full cap, market; other hours nothing
  TOPA<k>   (d) top-k |Ŝ| hours full cap market, other hours A

  .venv/bin/python -I research/sf60_a5/shape.py --procs 8
"""
from __future__ import annotations

import argparse
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "research/sf60_fills")]

from bot import backtest as bk  # noqa: E402
from bot._v1_backtest import load_curves  # noqa: E402
from bot._v2_backtest import clear_book  # noqa: E402
import books  # noqa: E402

LO, HI = -500.0, 4000.0
CANDS = ["A", "DAY", "DAYLIM", "DB6", "DB13", "OWN", "LIM", "TOP4", "TOP8", "TOP12", "TOPA4", "TOPA8"]


def flat(sgn, cap, n, sell_px=LO):
    if sgn == 0 or not np.isfinite(sgn):
        return []
    v = cap / n
    return [("buy", HI, v)] * n if sgn > 0 else [("sell", sell_px, v)] * n


def day_book(name, S, D, cap, n):
    S = np.asarray(S, float)
    ok = np.isfinite(S)
    ds = np.sign(np.nansum(S))
    A = [books.book("A", s, d, cap, n, LO, HI) for s, d in zip(S, D)]
    if name == "A":
        return A
    if name == "DAY":
        return [flat(ds, cap, n) if o else [] for o in ok]
    if name == "DAYLIM":
        return [flat(ds, cap, n, d - 8.0) if o else [] for o, d in zip(ok, D)]
    if name.startswith("DB"):
        T = float(name[2:])
        return [flat(np.sign(s) if abs(s) >= T else ds, cap, n) if o else [] for o, s in zip(ok, S)]
    if name == "OWN":
        return [flat(np.sign(s), cap, n) if o else [] for o, s in zip(ok, S)]
    if name == "LIM":
        out = []
        for a, d in zip(A, D):
            out.append([(sd, HI if sd == "buy" else d - 8.0, v) for sd, _, v in a])
        return out
    if name.startswith("TOP"):
        rest_a = name.startswith("TOPA")
        k = int(name[4:] if rest_a else name[3:])
        idx = set(np.argsort(-np.where(ok, np.abs(S), -1))[:k])
        return [flat(np.sign(s), cap, n) if (h in idx and o) else (A[h] if rest_a else []) for h, (o, s) in enumerate(zip(ok, S))]
    raise ValueError(name)


_G: dict = {}


def _init(rec, px, curves):
    _G.update(rec=rec, px=px, curves=curves)


def settle(job):
    name, cap, n, kreal = job
    rec, px, curves = _G["rec"], _G["px"], _G["curves"]
    out = []
    for day, g in rec.groupby("day", sort=True):
        bks = day_book(name, g.s_hat.values, (g.d_hat + g["shift"]).values, cap, n)
        pnl = mwh = 0.0
        for t, ob in zip(g.delivery_utc, bks):
            cv = curves.get(t)
            if not ob or cv is None or t not in px.index:
                continue
            pr = px.loc[t]
            if not np.isfinite(pr["realised"]):
                continue
            base, p, fills = clear_book(*cv, ob)
            net = sum(f if s == "buy" else -f for (s, _, _), f in zip(ob, fills))
            pnl += net * (pr["realised"] - kreal * net - (pr["da"] + p - base))
            mwh += abs(net)
        out.append({"day": day, "pnl": pnl, "mwh": mwh})
    return name, kreal, pd.DataFrame(out)


def stats(x: pd.Series) -> dict:
    return dict(delta_k=x.sum() / 1e3, t=x.mean() / x.std() * np.sqrt(len(x)) if x.std() > 0 else 0.0,
                ex_top5_k=x.sort_values().iloc[:-5].sum() / 1e3, d_pos=(x > 0).mean())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--procs", type=int, default=8)
    ap.add_argument("--ks", nargs="+", type=float, default=[0.0087, 0.0195, 0.028])
    a = ap.parse_args()
    rec = pd.concat([pd.read_parquet(f) for f in sorted(ROOT.glob("runs/research/sizing/rec_*.parquet"))], ignore_index=True)
    rec = rec.drop_duplicates("delivery_utc").sort_values("delivery_utc", ignore_index=True)
    arch = bk.newest_archive(bk.DEFAULT_HISTORY)
    px = bk.load_prices(arch).set_index("delivery_utc")
    cv = load_curves(arch)
    cv = {t: cv[t] for t in rec.delivery_utc if t in cv}
    jobs = [(c, 60.0, 10, k) for k in a.ks for c in CANDS]
    res = {}
    with Pool(a.procs, initializer=_init, initargs=(rec, px, cv)) as pool:
        for name, k, d in pool.imap_unordered(settle, jobs):
            res[(name, k)] = d.set_index("day").pnl
            print(f"done {name} K{k} total {d.pnl.sum()/1e3:.0f}k", flush=True)
    od = HERE / "out"
    od.mkdir(exist_ok=True)
    pd.DataFrame({f"{n}_K{k}": s for (n, k), s in res.items()}).to_csv(od / "hist_daily.csv")
    rows = []
    for k in a.ks:
        A = res[("A", k)]
        for c in CANDS:
            x = (res[(c, k)] - A).dropna()
            rows.append(dict(K=k, cand=c, total_k=res[(c, k)].sum() / 1e3) | stats(x)
                        | dict(jul_dec24_k=x[x.index.astype(str) >= "2024-07"].sum() / 1e3))
    T = pd.DataFrame(rows)
    T.to_csv(od / "hist_summary.csv", index=False)
    print(T.round(2).to_string(index=False))


if __name__ == "__main__":
    main()
