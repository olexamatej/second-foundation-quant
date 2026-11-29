"""180 MW sizing grid around the live v2rs book on the 550-day engine (research/sizing/evaluate.py), paired t-stats.

Adds sizers to evaluate (in memory only, evaluate.py untouched):
  v2rs<k>_<off>_<frac>   live v2rs split book: q = min(cap, |Ŝ|/2k); frac·q at +off EUR, rest on the v2 ladder
                         (v2rs0.0195_20_0.5 == agg20_0.5 == live)
  cap<C>                 live book with total q capped at C MW (< 180)

  uv run python -I research/own_impact/sizing180.py --kreal 0.0195 0.0075 --procs 8
Output: research/own_impact/cache/sizing/<kreal>/*.csv, summary printed (EUR/day vs live, paired t over days).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "research/sizing"))

import evaluate as ev  # noqa: E402

LIVE = "v2rs0.0195_20_0.5"
_orig = ev._sizer


def v2rs_book(s, d, q, n, lo, hi, off, frac):
    if not (np.isfinite(s) and np.isfinite(d)) or s == 0 or q <= 0:
        return []
    na = min(n, max(1, round(n * frac)))
    out = ev.tranches(s, d, q * frac, na, lo, hi, off=off)
    return out + (ev.tranches(s, d, q * (1 - frac), n - na, lo, hi) if na < n and frac < 1 else [])


def _sizer(name: str):
    if name.startswith("v2rs"):
        k, off, frac = (float(x) for x in name[4:].split("_"))
        return lambda s, d, cap, n, lo, hi: v2rs_book(s, d, min(cap, abs(s) / (2 * k)), n, lo, hi, off, frac)
    if name.startswith("cap"):
        C = float(name[3:])
        return lambda s, d, cap, n, lo, hi: v2rs_book(s, d, min(C, cap, abs(s) / (2 * ev.K0)), n, lo, hi, 20.0, 0.5)
    return _orig(name)


ev._sizer = _sizer  # fork-inherited by evaluate's Pool workers

VARIANTS = [LIVE, "agg20_0.5", "base",
            "v2rs0.015_20_0.5", "v2rs0.0233_20_0.5", "v2rs0.0271_20_0.5", "v2rs0.035_20_0.5",
            "v2rs0.0195_10_0.5", "v2rs0.0195_30_0.5", "v2rs0.0195_20_0.25", "v2rs0.0195_20_0.75",
            "cap150", "cap120"]


def table(out: Path) -> pd.DataFrame:
    ref = pd.read_csv(out / f"{LIVE}_180_10.csv").set_index("day").pnl
    rows = []
    for v in VARIANTS:
        f = out / f"{v}_180_10.csv"
        if not f.exists():
            continue
        d = pd.read_csv(f).set_index("day")
        x = (d.pnl - ref).dropna()
        rows.append(dict(variant=v, eur_day=d.pnl.mean(), d_vs_live=x.mean(), t=x.mean() / x.std() * np.sqrt(len(x)) if x.std() > 0 else 0,
                         d90=x.tail(90).mean(), t90=x.tail(90).mean() / x.tail(90).std() * np.sqrt(90) if x.tail(90).std() > 0 else 0,
                         mwh_day=d.filled_mwh.mean(), worst=d.pnl.min()))
    return pd.DataFrame(rows).set_index("variant")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--kreal", nargs="+", type=float, default=[0.0195])
    ap.add_argument("--crowd", type=float, default=0.0)
    ap.add_argument("--procs", type=int, default=8)
    ap.add_argument("--table-only", action="store_true")
    a = ap.parse_args()
    for kr in a.kreal:
        out = HERE / "cache" / "sizing" / f"kr{kr:g}_c{a.crowd:g}"
        if not a.table_only:
            sys.argv = ["evaluate.py", "--limits", "180", "--variants", *VARIANTS, "--kreal", str(kr),
                        "--crowd", str(a.crowd), "--procs", str(a.procs), "--out", str(out)]
            ev.main()
        print(f"\n### 180 MW, world realised k {kr}, crowd {a.crowd}  (paired vs live {LIVE}, 550 d)")
        print(table(out).round(2).to_string())


if __name__ == "__main__":
    main()
