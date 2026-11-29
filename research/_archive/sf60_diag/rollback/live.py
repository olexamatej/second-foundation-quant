"""Live re-clear of rollback candidates A/B/R/N on research/shadow_eval (live Ŝ inverted from live limits).

  SF_SNAP=/tmp/sfx/rollback .venv/bin/python -I research/sf60_diag/rollback/live.py
Outputs out/live/{summary,daily_hours,reproduction}.csv; also prints the split first-17 vs last-15 60 MW days.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "research/shadow_eval")]

import evaluate as sev  # noqa: E402

NIGHT = set(range(0, 6)) | set(range(20, 24))  # UTC, = pnl.jsonl "hour"
_T = [None]


class _TapDict(dict):
    """main() reads dh[t] right before building the candidate books for hour t: record t."""

    def __getitem__(self, t):
        _T[0] = t
        return dict.__getitem__(self, t)


_dh = sev.dhat_store
sev.dhat_store = lambda: _TapDict(_dh())
_book = sev.book


def book(s_hat, ref, cap, n, k_real=sev.K_LIVE, off=20.0, scale=1.0, night=1.0):
    h = _T[0].hour if _T[0] is not None else -1
    return _book(s_hat, ref, cap * scale * (night if h in NIGHT else 1.0), n, k_real=k_real, off=off)


sev.book = book
sev.CANDS = {"A": dict(k_real=0.0195, off=20.0), "B": dict(k_real=0.0195, off=0.0),
             "R": dict(k_real=0.0195, off=20.0, scale=2 / 3), "N": dict(k_real=0.0195, off=20.0, night=0.5)}
sev.OUT = HERE / "out" / "live"


def split() -> None:
    H = pd.read_csv(sev.OUT / "daily_hours.csv")
    a60 = H[(H.cap == 60)]
    days = sorted(a60.day.unique())
    print(f"\n== actual 60 MW/10 days: {len(days)} ({days[0]}..{days[-1]}) ==")
    for name, ds in (("all", days), ("first-17", days[:17]), ("last-15", days[-15:])):
        g = a60[a60.day.isin(ds)]
        for k in sev.K_REALISED:
            A = g.groupby("day")[f"pnl_actual_A_{k}"].sum()
            row = [f"{name:8s} K {k}: A {A.mean():8.0f}"]
            for c in ("B", "R", "N"):
                d = g.groupby("day")[f"pnl_actual_{c}_{k}"].sum() - A
                row.append(f"{c} Δ {d.mean():7.0f} (t {sev.tstat(d):5.2f})")
            print("  ".join(row))


if __name__ == "__main__":
    sev.main()
    split()
