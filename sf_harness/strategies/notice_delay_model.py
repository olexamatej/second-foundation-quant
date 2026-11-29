"""Walk-forward ridge logistic for NUC delay (notice_delay_audit). Probe-safe: row i uses only earlier rows' labels."""

from __future__ import annotations

import numpy as np

from sf_harness.problems.notice_delay_audit import MODEL_FEATURES

LAM = 1.0
LOG = {"n_versions", "since_last_pub_h", "since_first_pub_h", "lead_h", "duration_h"}


def design(df):
    cols = []
    for c in MODEL_FEATURES:
        v = df[c].to_numpy(float)
        cols.append(np.log1p(np.clip(v, 0, None)) if c in LOG else (np.clip(v, -200, 200) / 24 if c == "extended_before_h" else v))
    return np.column_stack(cols)


def fit(X, y, lam=LAM, iters=50):
    mu, sd = X.mean(0), X.std(0)
    sd[sd == 0] = 1.0
    A = np.column_stack([np.ones(len(X)), (X - mu) / sd])
    w = np.zeros(A.shape[1]); reg = lam * np.eye(A.shape[1]); reg[0, 0] = 0.0
    for _ in range(iters):
        p = 1 / (1 + np.exp(-A @ w))
        step = np.linalg.solve(A.T @ (A * (p * (1 - p))[:, None]) + reg, A.T @ (y - p) - reg @ w)
        w += step
        if np.abs(step).max() < 1e-8:
            break
    return mu, sd, w


def predict(model, X):
    mu, sd, w = model
    return 1 / (1 + np.exp(-(np.column_stack([np.ones(len(X)), (X - mu) / sd]) @ w)))


class NoticeDelayModel:
    name = "notice_delay_model"
    DEFAULTS: dict = {}

    def fit_predict(self, split, params):
        tr, te = split.train_df, split.test_df
        Xtr, Xte = design(tr), design(te)
        ytr, yte = tr["y"].to_numpy(float), te["y"].to_numpy(float)
        res_tr, res_te = tr["resolved_ns"].to_numpy(float), te["resolved_ns"].to_numpy(float)
        gate = te["gate_ns"].to_numpy(float)
        month = (te["gate_ns"].to_numpy(float) // (30 * 86400e9)).astype(int)
        out, cache = np.zeros(len(te)), {}
        for i in range(len(te)):
            key = (month[i], int((res_te[:i] < gate[i]).sum()))
            if key not in cache:
                use = res_te[:i] < gate[i]  # earlier rows whose label was known before this gate
                X = np.vstack([Xtr[res_tr < gate[i]], Xte[:i][use]]); y = np.concatenate([ytr[res_tr < gate[i]], yte[:i][use]])
                cache[key] = fit(X, y) if len(y) >= 10 and 0 < y.sum() < len(y) else None
            m = cache[key]
            out[i] = predict(m, Xte[i:i + 1])[0] if m is not None else float(ytr.mean())
        return out


STRATEGY = NoticeDelayModel()
