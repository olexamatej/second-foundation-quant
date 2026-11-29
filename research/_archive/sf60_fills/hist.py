"""History 550 d walk-forward at 60 (and 180) MW/10 for the sf60_fills candidates on research/sizing/evaluate.py.

  .venv/bin/python -I research/sf60_fills/hist.py [--procs 4]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "research/sizing"), str(HERE)]

import evaluate as ev  # noqa: E402
import books  # noqa: E402

_prev = ev._sizer
ev._sizer = lambda name: (lambda s, d, cap, n, lo, hi: books.book(name, s, d, cap, n, lo, hi)) if name in books.CANDS else _prev(name)
KS = (0.0087, 0.02, 0.028)


def table(out: Path, k: float, L: int) -> pd.DataFrame:
    a = pd.read_csv(out / f"A_{L}_10.csv").set_index("day").pnl
    rows = []
    for c in books.CANDS[1:]:
        x = (pd.read_csv(out / f"{c}_{L}_10.csv").set_index("day").pnl - a).dropna()
        mo = x.groupby(pd.Index(x.index.astype(str).str[:7])).sum()
        rows.append(dict(L=L, K=k, cand=c, A_eur_d=a.mean(), delta_eur_d=x.mean(), t=x.mean() / x.std() * np.sqrt(len(x)) if x.std() > 0 else 0,
                         drop_top5=x.sort_values().iloc[:-5].mean(), months_pos=int((mo > 0).sum()), months_neg=int((mo < 0).sum()),
                         d90=x.tail(90).mean(), days=len(x)))
    return pd.DataFrame(rows)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--procs", type=int, default=4)
    a = ap.parse_args()
    T = []
    for k in KS:
        out = HERE / "out" / "hist" / f"kr{k:g}"
        sys.argv = ["evaluate.py", "--limits", "60", "180", "--variants", *books.CANDS, "--kreal", str(k), "--procs", str(a.procs),
                    "--out", str(out)]
        ev.main()
        T += [table(out, k, 60), table(out, k, 180)]
    S = pd.concat(T)
    S.to_csv(HERE / "out" / "hist_summary.csv", index=False)
    pd.set_option("display.width", 200)
    print("\n== history 2023-07..2024-12, paired Δ(X − A) €/day ==")
    print(S.round({"A_eur_d": 0, "delta_eur_d": 0, "t": 2, "drop_top5": 0, "d90": 0}).to_string(index=False))
    # monthly table at 60 MW, K 0.02
    out = HERE / "out" / "hist" / "kr0.02"
    a = pd.read_csv(out / "A_60_10.csv").set_index("day").pnl
    M = {c: (pd.read_csv(out / f"{c}_60_10.csv").set_index("day").pnl - a).groupby(lambda d: str(d)[:7]).sum() for c in books.CANDS[1:]}
    print("\n== per month Δ, 60 MW, K 0.02 (€) ==")
    print(pd.DataFrame(M).round(0).to_string())


if __name__ == "__main__":
    main()
