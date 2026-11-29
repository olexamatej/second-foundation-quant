"""Live re-clear of placement candidate P1' (research/shadow_eval engine, live Ŝ inverted from the live limits).

F13: when |Ŝ| ≥ 13 the FULL q sits on the +20 ladder (FRAC 1); otherwise the live A book. Same side, same q.
F20: same with threshold 20. Live curves exist to 2025-09-03 only (as sf60_fills).
  SF_SNAP=/tmp/sf60f/snap uv run python -I research/sf_conf_size/live_p1.py
"""
import sys
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "research/shadow_eval"), str(ROOT / "research/sf60_fills")]
import evaluate as sev  # noqa: E402
import books  # noqa: E402

_book = sev.book


def book(s_hat, ref, cap, n, k_real=sev.K_LIVE, off=20.0, thr=None):
    if thr is None or abs(s_hat) < thr:
        return _book(s_hat, ref, cap, n, k_real=k_real, off=off)
    q = min(cap, abs(s_hat) / (2 * books.K0))
    return books._tr(s_hat, ref, q, n, sev.LO, sev.HI, off=20.0)


sev.book = book
sev.CANDS = {"A": {}, "F13": dict(thr=13.0), "F20": dict(thr=20.0)}
sev.OUT = HERE / "out_live"

if __name__ == "__main__":
    sev.main()
