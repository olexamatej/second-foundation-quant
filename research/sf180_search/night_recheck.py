"""Re-check of the "keep 00-05 UTC off" verdict on data that includes the winter (the REPORT used days to 12-21).

Same proxy and crowd worlds as search.py. Compares the full 24 h book with the 00-05 drop, at 60 MW (actual world)
and at 180 MW in each crowd world, over all days and split at 12-15 (the day the night block started working again).
Run (from research/sf180_search): ../../.venv/bin/python night_recheck.py > out_night_recheck.txt
"""
import numpy as np
import pandas as pd

from search import K_SIZE, KS, day_pnl, hrs, load, tstat

SPLIT = pd.Timestamp("2025-12-15")


def book(g: pd.DataFrame, qmax: float, night_off: bool) -> pd.Series:
    q = np.clip(g.s_hat / (2 * K_SIZE), -qmax, qmax)
    return q.where(~hrs(g.hr, 0, 5), 0) if night_off else q


def main() -> None:
    g = load()
    d = pd.to_datetime(pd.Series(sorted(g.d.unique())))
    early, late = list(d[d < SPLIT].dt.date), list(d[d >= SPLIT].dt.date)
    idx = lambda p, days: p[[x for x in p.index if pd.Timestamp(x).date() in set(days)]]
    print(f"days {d.min().date()}..{d.max().date()} n {len(d)}; before 12-15: {len(early)}, from 12-15: {len(late)}")
    print("Δ = full 24 h book − 00-05 off, EUR/day (positive: the full book is better)")
    for cap, worlds in ((60, (1,)), (180, (1, 1.68, 2.36))):
        for w in worlds:
            for k in KS:
                x = day_pnl(g, book(g, cap, False), k, w) - day_pnl(g, book(g, cap, True), k, w)
                a, b = idx(x, early), idx(x, late)
                print(f"cap {cap:3d} crowd x{w:<4} K {k:.4f}: all {x.mean():8,.0f} (t {tstat(x):5.2f}) | "
                      f"before 12-15 {a.mean():8,.0f} (t {tstat(a):5.2f}) | from 12-15 {b.mean():8,.0f} (t {tstat(b):5.2f})")
    print("\n180 MW size cap with the FULL 24 h book: Δ vs Qmax 180, EUR/day, all days (t)")
    for w in (1, 1.68, 2.36):
        for k in KS:
            base = day_pnl(g, book(g, 180, False), k, w)
            row = []
            for qm in (120, 90, 60, 45):
                x = day_pnl(g, book(g, qm, False), k, w) - base
                row.append(f"Qmax {qm}: {x.mean():8,.0f} ({tstat(x):5.2f})")
            print(f"crowd x{w:<4} K {k:.4f}: Qmax 180 mean {base.mean():8,.0f} | " + " | ".join(row))


if __name__ == "__main__":
    main()
