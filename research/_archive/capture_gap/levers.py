"""Levers vs BASELINE v2rs (agg20_0.5) at 60/180 MW, 10 orders/side, with self-impact. Read-only, no API.

Variants (total q = min(cap, |Ŝ|/2K) unchanged unless skipped):
  conf<T>   v2rs's +20 aggressive half only when |Ŝ| ≥ T, plain v2 ladder below T (offset conditioned on confidence)
  inv<T>    control: aggressive half only when |Ŝ| < T
  skip<T>   no trade when |Ŝ| < T, v2rs book otherwise (save impact on low-confidence hours)

History: research/aggr/h1_hist engine (recorded v2rb predictions runs/research/sizing/v2rb/rec_*.parquet, 2023-07..2024-12,
zero-team curve re-clear, realised − K·net). Live: v2rs snapshot days (/tmp/sfx/snap), D̂ backed out of the live
20 MW single-order limit (price = D̂ + sgn·(|Ŝ| − K·q)); own impact removed and books re-filled as in
research/sizing/live_replay.py (KREAL 0.0195 + KDA 0.0087 ≈ 0.028 €/MWh per MW).

  nice -n 19 .venv/bin/python research/capture_gap/levers.py
"""
from __future__ import annotations

import json
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "research" / "sizing"))

import evaluate as ev  # noqa: E402
from bot import backtest as bk  # noqa: E402
from bot._v1_backtest import load_curves  # noqa: E402
from bot._v2_backtest import clear_book  # noqa: E402
from bot.impact import REALISED_K_IMBALANCE  # noqa: E402

VARIANTS = ["base", "conf10", "conf15", "conf20", "inv10", "skip3", "skip5", "skip8", "conf999"]  # conf999 = plain v2rb ladder (reference)
LIMITS = [60.0, 180.0]
N = 10
LO, HI = -500.0, 4000.0
KREAL, KDA = 0.0195, 0.0087
V2RS = ev._sizer("agg20_0.5")
PLAIN = ev._sizer("top0")
_G: dict = {}


def book(name: str, s: float, d: float, cap: float) -> list:
    a = abs(s) if np.isfinite(s) else 0.0
    if name == "base":
        return V2RS(s, d, cap, N, LO, HI)
    T = float(name.lstrip("confinvskp"))
    if name.startswith("conf"):
        return (V2RS if a >= T else PLAIN)(s, d, cap, N, LO, HI)
    if name.startswith("inv"):
        return (V2RS if a < T else PLAIN)(s, d, cap, N, LO, HI)
    if name.startswith("skip"):
        return [] if a < T else V2RS(s, d, cap, N, LO, HI)
    raise ValueError(name)


def _init(rec, px, curves):
    _G.update(rec=rec, px=px, curves=curves)


def settle_hist(job):
    name, L = job
    rec, px, curves = _G["rec"], _G["px"], _G["curves"]
    out = {}
    for day, g in rec.groupby("day", sort=True):
        pnl = 0.0
        for r in g.itertuples(index=False):
            t = r.delivery_utc
            ob = book(name, r.s_hat, r.d_hat + r.shift, L)
            cv = curves.get(t)
            if not ob or cv is None or t not in px.index or not np.isfinite(px.at[t, "realised"]):
                continue
            b0, p, fills = clear_book(*cv, ob)
            net = sum(f if sd == "buy" else -f for (sd, _, _), f in zip(ob, fills))
            pnl += net * (px.at[t, "realised"] - REALISED_K_IMBALANCE * net - px.at[t, "da"] - (p - b0))
        out[day] = pnl
    return name, L, pd.Series(out)


def history() -> pd.DataFrame:
    rec = pd.concat([pd.read_parquet(f) for f in sorted((ROOT / "runs/research/sizing/v2rb").glob("rec_*.parquet"))])
    rec = rec.drop_duplicates("delivery_utc").sort_values("delivery_utc", ignore_index=True)
    archive = bk.newest_archive(bk.DEFAULT_HISTORY)
    px = bk.load_prices(archive).set_index("delivery_utc")
    curves = load_curves(archive)
    curves = {t: curves[t] for t in rec["delivery_utc"] if t in curves}
    res = {}
    with Pool(4, initializer=_init, initargs=(rec, px, curves)) as pool:
        for name, L, s in pool.imap_unordered(settle_hist, [(v, L) for L in LIMITS for v in VARIANTS]):
            res[(name, L)] = s
            print("hist", name, L, round(s.sum()), flush=True)
    return pd.DataFrame(res)


def live(snap: Path = Path("/tmp/sfx/snap")) -> pd.DataFrame:
    sys.path.insert(0, str(HERE))
    from decompose import load
    H = load(snap)
    q = np.minimum(20.0, H["s_hat"].abs() / (2 * KREAL))
    H["d_hat"] = H["price"] - H["sgn"] * (H["s_hat"].abs() - KREAL * q)
    res: dict = {}
    for r in H.itertuples(index=False):
        own = (r.filled or 0.0) * r.sgn
        real0, da0 = r.realised + KREAL * own, r.da - KDA * own
        for v in VARIANTS:
            for L in LIMITS:
                ob = sorted(book(v, r.s_hat, r.d_hat, L), key=lambda o: -o[1] if o[0] == "buy" else o[1])
                net = 0.0
                for sd, lim, vol in ob:
                    sg = 1.0 if sd == "buy" else -1.0
                    dap = da0 + KDA * (net + sg * vol)
                    if (lim >= dap) if sg > 0 else (lim <= dap):
                        net += sg * vol
                    else:
                        break
                pnl = net * (real0 - KREAL * net - (da0 + KDA * net))
                res.setdefault((v, L), {}).setdefault(r.day, 0.0)
                res[(v, L)][r.day] += pnl
    return pd.DataFrame(res)


def stats(d: pd.Series) -> dict:
    d = d.dropna()
    t = d.mean() / d.std(ddof=1) * np.sqrt(len(d)) if len(d) > 2 and d.std() > 0 else np.nan
    return dict(n=len(d), mean=round(d.mean(), 1), t=round(float(t), 2), pos=round(100 * float((d > 0).mean()), 1),
                total=round(d.sum()))


def summarize(P: pd.DataFrame, tag: str) -> pd.DataFrame:
    rows = []
    idx = pd.to_datetime(P.index)
    cut = int(len(P) * 0.7)
    for v in VARIANTS[1:]:
        for L in LIMITS:
            d = P[(v, L)] - P[("base", L)]
            row = dict(src=tag, variant=v, mw=L, base_mean=round(P[("base", L)].mean()), **stats(d))
            row |= {f"ho_{k}": x for k, x in stats(d.iloc[cut:]).items() if k in ("n", "mean", "t", "pos")}
            if tag == "hist":
                for qn, x in d.groupby(idx.to_period("Q").astype(str)):
                    row[qn] = round(x.mean())
            rows.append(row)
    return pd.DataFrame(rows)


def main() -> None:
    L = live()
    L.to_csv(HERE / "live_daily.csv")
    SL = summarize(L, "live")
    print(SL.to_string(), flush=True)
    Hh = history()
    Hh.to_csv(HERE / "hist_daily.csv")
    SH = summarize(Hh, "hist")
    print(SH.to_string())
    pd.concat([SH, SL]).to_csv(HERE / "summary.csv", index=False)


if __name__ == "__main__":
    main()
