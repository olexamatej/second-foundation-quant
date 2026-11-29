"""Live re-clear of the pre-registered crowd-net correction C vs live A (README.md).

  SF_SNAP=/tmp/sfx/rollback .venv/bin/python -I research/sf_ideas/crowd_net/live.py
Writes out/live/daily_hours.csv (engine) and out/summary.md (paired Δ, worlds).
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

K_C, A_F, B_F = -0.0205, 19.03, 109.1  # frozen, fit on 60 MW days 07-31..08-16
CUT = "2025-08-16"
FIRST60 = "2025-07-31"


def s_corr(s: float, cap: float) -> float:
    return s + K_C * (cap / 60.0) * (A_F * s + B_F)


_book = sev.book


def book(s_hat, ref, cap, n, k_real=sev.K_LIVE, off=20.0, crowd=False):
    return _book(s_corr(s_hat, cap) if crowd else s_hat, ref, cap, n, k_real=k_real, off=off)


sev.book = book
sev.CANDS = {"A": dict(k_real=0.0195, off=20.0), "C": dict(k_real=0.0195, off=20.0, crowd=True)}
sev.CURVE_DIRS = sev.CURVE_DIRS + (ROOT / "research/live_impact/cache",)
sev.OUT = HERE / "out" / "live"
_ld = sev.live_days
sev.live_days = lambda: {d: r for d, r in _ld().items() if d >= FIRST60}


def t(x):
    return sev.tstat(x)


def summarise() -> None:
    H = pd.read_csv(sev.OUT / "daily_hours.csv")
    L = pd.read_csv(ROOT / "research/live_impact/out/hours.csv", usecols=["t", "day", "others"])
    L["hour"] = pd.to_datetime(L.t).dt.hour
    H = H.merge(L[["day", "hour", "others"]], on=["day", "hour"], how="left")
    H = H[H.cap == 60].copy()
    miss = H.others.isna().sum()
    H["others"] = H.others.fillna(0.0)
    sgA = np.sign(H.s_hat)
    lines = [f"60 MW hours {len(H)}, days {H.day.nunique()} ({H.day.min()}..{H.day.max()}), hours without others flow: {miss}", ""]
    Ks = sev.K_REALISED
    pre35 = sorted(d for d in H.day.unique() if d <= "2025-09-03")
    val = [d for d in pre35 if d > CUT]
    rows = []

    def cell(g, st, w, k):
        """Daily paired Δ(C − A) at setting st in crowd world ×w."""
        cap = 60.0 if st != "p180" else 180.0
        sgC = np.sign(g.s_hat.map(lambda s: s_corr(s, cap)))
        dR = K_C * (w - 1) * g.others
        pa = g[f"pnl_{st}_A_{k}"] + sgA.loc[g.index] * g[f"mw_{st}_A"] * dR
        pc = g[f"pnl_{st}_C_{k}"] + sgC * g[f"mw_{st}_C"] * dR
        return pa.groupby(g.day).sum(), pc.groupby(g.day).sum()

    for label, ds in (("all-35 (pre-reg)", pre35), ("validation-18", val), ("all incl. 09-04+", sorted(H.day.unique()))):
        g = H[H.day.isin(ds)]
        for st, worlds in (("actual", (1,)), ("p180", (3, 2, 1))):
            for w in worlds:
                for k in Ks:
                    a, c = cell(g, st, w, k)
                    d = c - a
                    dd = d.sort_values()
                    mo = d.groupby(d.index.str[:7]).sum()
                    rows.append(dict(sample=label, setting=st, world=f"x{w}", K=k, days=len(d), A=a.mean(), dC=d.mean(),
                                     t=t(d), drop_top5=dd.iloc[:-5].mean() if len(dd) > 5 else np.nan,
                                     pos_days=int((d > 0).sum()), months_pos=int((mo > 0).sum()), months_neg=int((mo < 0).sum())))
    R = pd.DataFrame(rows)
    R.to_csv(HERE / "out" / "summary.csv", index=False)
    lines.append(R.round({"A": 0, "dC": 0, "t": 2, "drop_top5": 0}).to_string(index=False))
    (HERE / "out" / "summary.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    if "--summary-only" not in sys.argv:
        sev.main()
    summarise()
