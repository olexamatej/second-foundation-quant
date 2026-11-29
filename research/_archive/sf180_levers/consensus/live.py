"""Live replay (research/shadow_eval) of the consensus-disagreement shrink variants vs A.

  SF_SNAP=/tmp/sfx/rollback .venv/bin/python -I research/sf180_levers/consensus/live.py
Priors use per-hour DA and realised from the live pnl.jsonl (latest non-voided record per day).
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(HERE), str(ROOT), str(ROOT / "research/shadow_eval")]

import evaluate as sev  # noqa: E402
from priors import mult, priors  # noqa: E402

_T = [None]


class _TapDict(dict):
    def __getitem__(self, t):
        _T[0] = t
        return dict.__getitem__(self, t)


_dh = sev.dhat_store
sev.dhat_store = lambda: _TapDict(_dh())
_book = sev.book


def _spread() -> pd.Series:
    by_day = {}
    for l in open(Path(os.environ.get("SF_SNAP", "/tmp/sfx/shadow")) / "pnl.jsonl"):
        r = json.loads(l)
        if not r.get("voided_by"):
            by_day[r["day"]] = r
    s = {}
    for day, r in by_day.items():
        for h in r["hours"]:
            if h.get("realised") is not None and h.get("da") is not None:
                s[pd.Timestamp(day, tz="UTC") + pd.Timedelta(hours=int(h["hour"]))] = h["realised"] - h["da"]
    sp = pd.Series(s).sort_index()
    return sp, sorted(by_day)


SP, DAYS = _spread()
P = priors(SP, DAYS)


def book(s_hat, ref, cap, n, k_real=sev.K_LIVE, off=20.0, prior=None, m=1.0):
    k = mult(P[prior].get(_T[0], 0.0), s_hat, m) if prior else 1.0
    return _book(s_hat, ref, cap, n, k_real=k_real, off=off) if k == 1.0 else (
        _book(s_hat, ref, min(cap, abs(s_hat) / (2 * k_real)) * k, n, k_real=k_real, off=off) if k > 0 else [])


sev.book = book
sev.CANDS = {"A": dict(k_real=0.0195, off=20.0)} | {
    f"{p}_{m:g}": dict(k_real=0.0195, off=20.0, prior=p, m=m) for p in ("hb", "dr", "l1") for m in (0.0, 0.5)}
sev.OUT = HERE / "out" / "live"
sev.report = lambda H, R, skipped, lag: H.to_csv(sev.OUT / "hours.csv", index=False)


def summarize() -> None:
    H = pd.read_csv(sev.OUT / "hours.csv")
    rows = []
    for st in ("p180", "actual"):
        g = H if st == "p180" else H[H.cap == 60]
        for k in sev.K_REALISED:
            A = g.groupby("day")[f"pnl_{st}_A_{k}"].sum()
            for c in list(sev.CANDS)[1:]:
                d = (g.groupby("day")[f"pnl_{st}_{c}_{k}"].sum() - A)
                mo = d.groupby(d.index.str[:7]).sum()
                rows.append(dict(set=st, K=k, cand=c, days=len(d), A_eur_d=A.mean(), delta=d.mean(), t=sev.tstat(d),
                                 drop_top5=d.sort_values().iloc[:-5].mean(), mpos=int((mo > 0).sum()), mneg=int((mo < 0).sum())))
    S = pd.DataFrame(rows)
    S.to_csv(HERE / "out" / "live_summary.csv", index=False)
    pd.set_option("display.width", 200)
    print(S.round(2).to_string(index=False))


if __name__ == "__main__":
    sev.OUT.mkdir(parents=True, exist_ok=True)
    sev.main()
    summarize()
