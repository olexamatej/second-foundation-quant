"""720-day 180 MW projection from the multi-agent sim (out/runs) + regret matrix.

Paths: sim calendar 2026-11-22.. (720 d); each sim day draws a 5-day block of history days from the same calendar
month (common random numbers: every variant/world sees the same history days). P(1.) = P(G0 + Σ(us − Mixstars) > 0).
H = history as is; L = live/hist ratios from research/rival_proxy (us ×0.95, Mixstars ×1.24).

  uv run python -I research/crowd_sim/mc.py
"""
from __future__ import annotations

import itertools
from pathlib import Path

import numpy as np
import pandas as pd

OUT = Path(__file__).resolve().parent / "out"
RUNS = OUT / "runs"
NP, DAYS, BLK = 2000, 720, 5
G0S = (-20_000.0, 0.0, 20_000.0)
# Prior over worlds (stated, not estimated): crowd size, realised k, rival behaviour.
PN = {0: 0.15, 3: 0.30, 5: 0.35, 10: 0.20}
PK = {0.0: 0.40, 0.0075: 0.35, 0.015: 0.25}
PM = {"full": 0.35, "half": 0.15, "adapt": 0.20, "limit": 0.15, "drop": 0.15}


def load() -> dict:
    R = {}
    for f in RUNS.glob("*.csv"):
        o, n, m, k = f.stem.split("_")
        R[(o, int(n[1:]), m, float(k[1:]))] = pd.read_csv(f).set_index("day")
    return R


def paths(days: pd.Index, rng) -> np.ndarray:
    """(NP, DAYS) indices into `days`, month-matched 5-day blocks."""
    d = pd.to_datetime(days)
    by_m = {m: np.flatnonzero(d.month == m) for m in range(1, 13)}
    cal = pd.date_range("2026-11-22", periods=DAYS, freq="D")
    idx = np.empty((NP, DAYS), int)
    for j0 in range(0, DAYS, BLK):
        m = cal[j0].month
        st = rng.choice(by_m[m], NP)
        for b in range(min(BLK, DAYS - j0)):
            idx[:, j0 + b] = np.minimum(st + b, len(days) - 1)
    return idx


def main() -> None:
    R = load()
    days = next(iter(R.values())).index
    idx = paths(days, np.random.default_rng(11))
    rows = []
    for key, d in R.items():
        us, mx = d["us"].reindex(days).fillna(0).values, d["mix"].reindex(days).fillna(0).values
        su, sm = us[idx].sum(1), mx[idx].sum(1)
        r = dict(zip(("ours", "N", "mode", "k"), key), us_d=us.mean(), mix_d=mx.mean(),
                 us720=su.mean(), mix720=sm.mean(), us720_p05=np.percentile(su, 5))
        for g in G0S:
            r[f"P1_H{g/1000:+.0f}k"] = float((g + su - sm > 0).mean())
            r[f"P1_L{g/1000:+.0f}k"] = float((g + 0.95 * su - 1.24 * sm > 0).mean())
        rows.append(r)
    T = pd.DataFrame(rows)
    T["w"] = [PN.get(n, 0) * PK.get(k, 0) * PM.get(m, 0) if n else PN[0] * PK.get(k, 0) * (m == "full")
              for n, m, k in zip(T.N, T["mode"], T.k)]
    T.to_csv(OUT / "mc_table.csv", index=False)
    real = T[T.k.isin(PK) & (T["mode"] != "none")]
    pd.set_option("display.width", 250, "display.max_columns", 40, "display.max_rows", 400)
    for col, name in (("us720", "E[our PnL 720 d] M EUR"), ("P1_H+0k", "P(1.) H G0=0"), ("P1_L+0k", "P(1.) L G0=0"),
                      ("P1_L-20k", "P(1.) L G0=−20k")):
        M = real.pivot_table(index="ours", columns=["k", "N", "mode"], values=col)
        best = M.max(axis=0)
        reg = best - M
        w = real.drop_duplicates(["N", "mode", "k"]).set_index(["k", "N", "mode"])["w"].reindex(M.columns).fillna(0)
        w = w / w.sum()
        s = pd.DataFrame({"E_w": (M * w).sum(1), "min": M.min(1), "max_regret": reg.max(1), "E_regret": (reg * w).sum(1)})
        scale = 1e6 if col == "us720" else 1
        print(f"\n### {name}\n" + (s / scale).round(3).sort_values("E_w", ascending=False).to_string())
        (s / scale).round(4).to_csv(OUT / f"regret_{col}.csv")
        M.to_csv(OUT / f"matrix_{col}.csv")


if __name__ == "__main__":
    main()
