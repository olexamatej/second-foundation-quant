"""History 550 d at 60 MW/10 for kbooks variants on research/sizing/evaluate.py, engine kreal ∈ {0.0087, 0.02, 0.028}.

  .venv/bin/python -I research/sf_r2_k2/hist.py
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "research/sizing"), str(HERE), str(ROOT / "research/sf60_fills")]

import evaluate as ev  # noqa: E402
import kbooks  # noqa: E402
import books  # noqa: E402

_prev = ev._sizer
ev._sizer = lambda name: (lambda s, d, cap, n, lo, hi: kbooks.book(name, s, d, cap, n, lo, hi)) if name.startswith("H13_") else \
    (lambda s, d, cap, n, lo, hi: books.book(name, s, d, cap, n, lo, hi)) if name == "H13" else _prev(name)

if __name__ == "__main__":
    for k in (0.0087, 0.02, 0.028):
        sys.argv = ["evaluate.py", "--limits", "60", "--variants", "H13", *kbooks.CANDS, "--kreal", str(k), "--procs", "6",
                    "--out", str(HERE / "out" / f"kr{k:g}")]
        ev.main()
