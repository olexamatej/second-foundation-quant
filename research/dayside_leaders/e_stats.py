"""dayside_leaders step E: paired daily Δ tables (history engine, live re-clear, live proxy) -> out_e.txt.
Run: .venv/bin/python -I research/dayside_leaders/e_stats.py
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DATA = ROOT / "data/dayside_leaders"


def tt(d):
    n = len(d)
    return d.mean() / (d.std(ddof=1) / np.sqrt(n)) if n > 2 and d.std() > 0 else np.nan


def paired(base: pd.Series, alt: pd.Series) -> dict:
    d = (alt - base).dropna().sort_index()
    n = len(d)
    mo = d.groupby(pd.to_datetime(d.index).strftime("%Y-%m")).sum()
    h1, h2 = d.iloc[: n // 2], d.iloc[n // 2:]
    return dict(n=n, per_day=d.mean(), t=tt(d), ex5=d.sort_values().iloc[:-5].mean(), mpos=int((mo > 0).sum()),
                mneg=int((mo < 0).sum()), t1=tt(h1), t2=tt(h2), m1=h1.mean(), m2=h2.mean())


HDR = ("| test | variant | K | days | Δ €/day | t | ex-top-5 €/day | months +/− | half1 €/d (t) | half2 €/d (t) |\n"
       "|---|---|---|---|---|---|---|---|---|---|")


def fmt(test, v, k, s):
    return (f"| {test} | {v} | {k} | {s['n']} | {s['per_day']:+.0f} | {s['t']:+.2f} | {s['ex5']:+.0f} | {s['mpos']}/{s['mneg']} | "
            f"{s['m1']:+.0f} ({s['t1']:+.2f}) | {s['m2']:+.0f} ({s['t2']:+.2f}) |")


def main():
    L = [HDR]
    res = {}
    for k in (0.0087, 0.02, 0.028):
        b = pd.read_csv(DATA / f"bt/base_60_k{k}.csv", index_col="day").pnl
        for v in ("c10", "c20", "c40", "yfree20"):
            a = pd.read_csv(DATA / f"bt/{v}_60_k{k}.csv", index_col="day").pnl
            s = paired(b, a); res[("hist", v, k)] = s
            L.append(fmt("history 2023-07..2024-12", v, k, s))
    for src, lab in (("live_reclear", "live re-clear 60MW"), ("live_proxy", "live proxy 60MW"), ("live_proxy", "live proxy all")):
        R = pd.read_csv(DATA / f"{src}.csv")
        if lab == "live proxy 60MW":
            R = R[R.cap == 60]
        g = R.groupby("day").sum(numeric_only=True)
        for k in (0.0087, 0.0195, 0.028):
            for v in ("c10", "c20", "c40", "yfree20"):
                s = paired(g[f"base|{k}"], g[f"{v}|{k}"]); res[(lab, v, k)] = s
                L.append(fmt(lab, v, k, s))
    L.append("\nTier B z = (t_hist[K0.02] + t_live[K0.0195])/√2:")
    for v in ("c10", "c20", "c40", "yfree20"):
        th = res[("hist", v, 0.02)]["t"]
        for lab in ("live re-clear 60MW", "live proxy 60MW", "live proxy all"):
            tl = res[(lab, v, 0.0195)]["t"]
            L.append(f"  {v:8s} vs {lab:20s}: t_hist {th:+.2f} t_live {tl:+.2f} z {(th + tl) / np.sqrt(2):+.2f}")
    txt = "\n".join(L)
    (HERE / "out_e.txt").write_text(txt + "\n")
    print(txt)


if __name__ == "__main__":
    main()
