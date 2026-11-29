"""Linear proxy (no curve re-clear) for the res14 / solar candidates over our realised net, full history + fresh r3.
inc_d = sum_h q1(yc - K q1) - n(yc - K n), q1 = clip(n + dq, +-180), yc = y + K n (own impact removed); K 0.0195, 0.03.
  .venv/bin/python -I research/reclear3_res14/proxy.py > research/reclear3_res14/out_proxy.txt
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import signals  # noqa: E402

P, check = signals.panel()
O = signals.overlays(P)
Y, N = O["_Y"], O["_N"]
print("panel check (krejzac vs fresh r3.csv on overlap):", check)
print("panel", Y.index[0], "..", Y.index[-1], " complete days", int(Y.notna().all(axis=1).sum()))

PER = [("hist 2023-24", "2023-01-01", "2025-01-01"), ("r1 2025H1", "2025-01-01", "2025-07-31"),
       ("r2 60MW", "2025-07-31", "2026-11-23"), ("r3 full", "2026-11-23", "9999"),
       ("r3 ..04-04", "2026-11-23", "2027-04-05"), ("r3 04-05..", "2027-04-05", "9999"),
       ("OOS 07-01..", "2027-07-01", "9999")]


def inc(dq, K):
    yc = Y + K * N
    q1 = (N + dq).clip(-180, 180)
    return ((q1 * (yc - K * q1)) - N * (yc - K * N)).sum(axis=1).where(Y.notna().all(axis=1))


def st(x):
    x = x.dropna()
    if len(x) < 3:
        return dict(n=len(x))
    t = x.mean() / x.std(ddof=1) * np.sqrt(len(x))
    return dict(n=len(x), mean=round(x.mean()), t=round(t, 2), ex5=round(x.sort_values().iloc[:-5].mean()),
                worst=round(x.min()))


rows = []
for name in ("res14", "A28", "solar", "solar+res14"):
    for K in (0.0195, 0.03):
        x = inc(O[name], K)
        for pl, a, b in PER:
            s = x[(x.index >= a) & (x.index < b)]
            rows.append(dict(cand=name, K=K, period=pl, **st(s)))
        if K == 0.0195:
            r3 = x[x.index >= "2026-11-23"].dropna()
            print(f"{name} r3 months K0.0195:", " ".join(f"{k[2:]}:{v:+.0f}" for k, v in r3.groupby(r3.index.str[:7]).mean().items()))
R = pd.DataFrame(rows)
pd.set_option("display.width", 200)
print(R.to_string(index=False))
g56, g28 = O["_gate56"].g, O["_gate28"].g
print("gate56 on-share by period:", {pl: round(float(g56[(g56.index >= a) & (g56.index < b)].mean()), 2) for pl, a, b in PER})
print("gate28 on-share by period:", {pl: round(float(g28[(g28.index >= a) & (g28.index < b)].mean()), 2) for pl, a, b in PER})
R.to_csv(Path(__file__).resolve().parent / "out_proxy.csv", index=False)
