"""Fairer crowd×3 PROXY: only the |Ŝ|-predictable part of the residual (the crowd tax, WF bucket mean of sign·res)
triples; the unpredictable residual noise is unchanged. realised' = realised + 2·sign(Ŝ)·tax_hat.
Also crowd×1.5. Re-runs base and candidate 1 (5 buckets) and 2b/3 with the |Ŝ|-only forecast.
Run: .venv/bin/python -I research/deep_audit/r2v_R2V7/crowd_fair.py
"""
import numpy as np
import pandas as pd

import analyse as A

H = A.H
sg = A.sg
b = pd.cut(H.s.abs(), A.EDGES, labels=False, right=False).to_numpy()
y = sg * H.residual.to_numpy()
tax = np.full(len(H), np.nan)
for i, d in enumerate(A.DAYS):
    tr = (H.day < d).to_numpy(); te = (H.day == d).to_numpy()
    if i < A.MIN_TRAIN:
        tr = np.ones(len(H), bool)  # warm-up: full-sample bucket mean (scenario only, not a trading input)
    mu = pd.Series(y[tr]).groupby(b[tr]).mean()
    tax[te] = pd.Series(b[te]).map(mu).to_numpy()
for mult in (1.5, 3.0):
    def P(n, g):
        return A.pnl(n, g) + (mult - 1) * n * sg * tax
    b60, b180 = P(H.n_b60.to_numpy(), H.g_b60.to_numpy()), P(H.n_b180.to_numpy(), H.g_b180.to_numpy())
    d = pd.Series(b180, H.index).groupby(H.day).sum()
    print(f"\n== crowd×{mult} on the predictable tax only: base180 {d.mean():+.0f}/d t {A.hac_t(d.to_numpy()):+.2f}")
    A.report(f"cap180 crowd×{mult}fair vs cap60(×1)", b180, A.pnl(H.n_b60.to_numpy(), H.g_b60.to_numpy()))
    m = A.wf_bucket_mask(b180, A.EDGES)
    A.report(f"1 5 buckets cap180 crowd×{mult}fair", b180 * m, b180)
    print(f"   share sized {m.mean():.2f}")
    m60 = A.wf_bucket_mask(b60, A.EDGES)
    A.report(f"1 5 buckets cap60 crowd×{mult}fair", b60 * m60, b60)
    # half-size (cap 90) as a non-gated comparator
    n, g = A.run(H.s.to_numpy(), 90.0)
    A.report(f"cap90 flat crowd×{mult}fair vs cap180", P(n, g), b180)
    n, g = A.run(H.s.to_numpy(), 60.0)
    A.report(f"cap60 flat crowd×{mult}fair vs cap180", P(n, g), b180)
