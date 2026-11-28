"""Live re-clear of the sf60_fills candidates on research/shadow_eval (live Ŝ inverted from the live limits).

  SF_SNAP=/tmp/sf60f/snap .venv/bin/python -I research/sf60_fills/live.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "research/shadow_eval"), str(HERE)]

import evaluate as sev  # noqa: E402
import books  # noqa: E402

_book = sev.book


def book(s_hat, ref, cap, n, k_real=sev.K_LIVE, off=20.0, cand=None):
    if cand is None:  # inversion / reproduction path: the exact live book
        return _book(s_hat, ref, cap, n, k_real=k_real, off=off)
    return books.book(cand, s_hat, ref, cap, n, sev.LO, sev.HI)


sev.book = book
sev.CANDS = {c: dict(cand=c) for c in books.CANDS}
sev.OUT = HERE / "out" / "live"
sev.OUT.parent.mkdir(exist_ok=True)


def extra() -> None:
    H = pd.read_csv(sev.OUT / "daily_hours.csv")
    g = H[H.cap == 60]
    print(f"\n== actual 60 MW/10 days {g.day.nunique()} ({g.day.min()}..{g.day.max()}): Δ vs A €/day (t), drop-top-5 ==")
    for c in books.CANDS[1:]:
        row = [f"{c:4s}"]
        for k in sev.K_REALISED:
            A = g.groupby("day")[f"pnl_actual_A_{k}"].sum()
            d = g.groupby("day")[f"pnl_actual_{c}_{k}"].sum() - A
            row.append(f"K{k}: {d.mean():7.0f} ({sev.tstat(d):5.2f}) dt5 {d.sort_values().iloc[:-5].mean():6.0f}")
        print("  ".join(row))


if __name__ == "__main__":
    sev.main()
    extra()
