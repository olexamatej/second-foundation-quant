"""History (550 d, 180 MW/10) for rollback candidates A/B/R/N on the research/sizing engine.

  .venv/bin/python -I research/sf60_diag/rollback/hist180.py [--procs 8]
Writes out/hist/kr<K>/*.csv; prints paired Δ vs A per K (t, drop-top-5, months +/-).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "research/sizing"), str(ROOT / "research/own_impact")]

import evaluate as ev  # noqa: E402
import sizing180 as s180  # noqa: E402  (patches ev._sizer with v2rs<k>_<off>_<frac>)

NIGHT = set(range(0, 6)) | set(range(20, 24))  # UTC
K0 = ev.K0
_HOUR = [0]


class _HourTap:
    """ev.settle reads PROF20[t.hour] once per product before building the book: record the hour."""

    def __init__(self, arr):
        self.arr = arr

    def __getitem__(self, h):
        _HOUR[0] = int(h)
        return self.arr[h]


ev.PROF20 = _HourTap(ev.PROF20)
_prev = ev._sizer


def _sizer(name: str):
    if name == "A":
        return _prev("v2rs0.0195_20_0.5")
    if name == "B":
        return _prev("base")
    if name == "R":
        return lambda s, d, cap, n, lo, hi: s180.v2rs_book(s, d, min(cap * 2 / 3, abs(s) / (2 * K0)), n, lo, hi, 20.0, 0.5)
    if name == "N":
        return lambda s, d, cap, n, lo, hi: s180.v2rs_book(
            s, d, min(cap * (0.5 if _HOUR[0] in NIGHT else 1.0), abs(s) / (2 * K0)), n, lo, hi, 20.0, 0.5)
    return _prev(name)


ev._sizer = _sizer
CANDS = ["A", "B", "R", "N"]
KS = (0.0087, 0.02, 0.028)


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
    T = []
    for k in KS:
        out = HERE / "out" / "hist" / f"kr{k:g}"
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
