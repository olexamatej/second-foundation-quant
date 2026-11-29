"""History (550 d, 180 MW/10) for consensus-disagreement shrink variants vs A, K 0.0087/0.02/0.028.

  .venv/bin/python -I research/sf180_levers/consensus/hist.py [--procs 8]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(HERE), str(ROOT), str(ROOT / "research/sizing"), str(ROOT / "research/own_impact")]

import evaluate as ev  # noqa: E402
import sizing180 as s180  # noqa: E402
from priors import mult, priors  # noqa: E402

CANDS = ["A", "hb_0", "hb_0.5", "dr_0", "dr_0.5", "l1_0", "l1_0.5"]
KS = (0.0087, 0.02, 0.028)
_T = [None]
P: dict = {}

def _sizer_factory(prev):
    def _sizer(name):
        if name == "A":
            return prev("v2rs0.0195_20_0.5")
        if "_" in name and name.split("_")[0] in ("hb", "dr", "l1"):
            pn, m = name.split("_")
            m = float(m)

            def fn(s, d, cap, n, lo, hi):
                k = mult(P[pn].get(_T[0], 0.0), s, m)
                return s180.v2rs_book(s, d, min(cap, abs(s) / (2 * ev.K0)) * k, n, lo, hi, 20.0, 0.5)
            return fn
        return prev(name)
    return _sizer


class _DeliveryTap:
    """ev.settle reads PROF20[t.hour] once per product, in rec order, before building the book.
    Rec rows are visited in (day, delivery) order; reconstruct t from a per-process cursor over rec."""

    def __init__(self, arr):
        self.arr = arr
        self.it = None

    def __getitem__(self, h):
        if self.it is None:
            self.it = iter(ev._G["rec"].groupby("day", sort=True))
            self.rows = iter(())
        while True:
            t = next(self.rows, None)
            if t is not None:
                break
            _, g = next(self.it)
            self.rows = iter(g.delivery_utc.tolist())
        assert t.hour == int(h)
        _T[0] = t
        return self.arr[h]


def _init(rec, prices, curves, kreal, crowd):
    ev._G.update(rec=rec, px=prices.set_index("delivery_utc"), curves=curves, kreal=kreal, crowd=crowd)
    sp = prices.set_index("delivery_utc")
    P.update(priors(sp["realised"] - sp["da"], sorted(rec["day"].unique())))


def settle_job(job):
    ev.PROF20 = _DeliveryTap(np.asarray(_PROF))  # fresh cursor per job
    return ev.settle(job)


_PROF = np.array(ev.PROF20)
ev._sizer = _sizer_factory(ev._sizer)


def table(out: Path, k: float) -> pd.DataFrame:
    a = pd.read_csv(out / "A_180_10.csv").set_index("day").pnl
    rows = []
    for c in CANDS[1:]:
        x = (pd.read_csv(out / f"{c}_180_10.csv").set_index("day").pnl - a).dropna()
        mo = x.groupby(pd.Index(x.index.astype(str).str[:7])).sum()
        top = x.sort_values().iloc[:-5]
        rows.append(dict(K=k, cand=c, A_eur_d=a.mean(), delta_eur_d=x.mean(), t=x.mean() / x.std() * np.sqrt(len(x)),
                         drop_top5=top.mean(), months_pos=int((mo > 0).sum()), months_neg=int((mo < 0).sum()), days=len(x)))
    return pd.DataFrame(rows)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--procs", type=int, default=8)
    a = ap.parse_args()
    ev._init = _init
    from multiprocessing import pool as _mp
    orig_imap = _mp.Pool.imap_unordered
    _mp.Pool.imap_unordered = lambda self, f, it, *aa, **kk: orig_imap(self, settle_job, it, *aa, **kk)
    T = []
    for k in KS:
        out = HERE / "out" / "hist" / f"kr{k:g}"
        if out.exists():
            for f in out.glob("*"):
                f.unlink()
        sys.argv = ["evaluate.py", "--limits", "180", "--variants", *CANDS, "--kreal", str(k), "--procs", str(a.procs),
                    "--out", str(out)]
        ev.main()
        T.append(table(out, k))
    S = pd.concat(T)
    S.to_csv(HERE / "out" / "hist_summary.csv", index=False)
    print("\n== history 2023-07..2024-12, 180 MW/10, paired Δ(X − A) €/day ==")
    print(S.round({"A_eur_d": 0, "delta_eur_d": 0, "t": 2, "drop_top5": 0}).to_string(index=False))


if __name__ == "__main__":
    main()
