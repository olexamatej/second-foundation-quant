"""dayside_direction step 2: pre-registered day-direction model, signal metrics, commit book and overlay (README).

  nice .venv/bin/python -I research/dayside_direction/eval.py | tee research/dayside_direction/out_eval.txt
"""
from __future__ import annotations

from pathlib import Path

import warnings
import numpy as np
warnings.filterwarnings("ignore")
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
D_ = ROOT / "data/dayside_direction"
FULL = ["shm", "nla", "nlr", "ramp", "tha", "daf", "wkend"]
NEW = FULL[1:]
NAIVE = ["shm"]
LAM, CAP, FS = 10.0, 60.0, 10.0
KS = (0.0087, 0.0195, 0.028)
K0 = 0.0195


def fit(X, y):
    mu, sd = X.mean(0), X.std(0) + 1e-9
    Z = (X - mu) / sd
    b = np.linalg.solve(Z.T @ Z + LAM * np.eye(Z.shape[1]), Z.T @ (y - y.mean()))
    return mu, sd, b, y.mean()


def pred(m, X):
    mu, sd, b, c = m
    return c + ((X - mu) / sd) @ b


def walk(d, cols, start=120, step=30):
    out = pd.Series(np.nan, index=d.index)
    for i in range(start, len(d), step):
        tr, te = d.iloc[:i], d.iloc[i:i + step]
        out.iloc[i:i + step] = pred(fit(tr[cols].to_numpy(), tr.y.to_numpy()), te[cols].to_numpy())
    return out


def frozen(tr, te, cols):
    return pd.Series(pred(fit(tr[cols].to_numpy(), tr.y.to_numpy()), te[cols].to_numpy()), index=te.index)


def auc(p, y):
    pos, neg = p[y > 0], p[y <= 0]
    r = pd.concat([pos, neg]).rank()
    return (r.iloc[:len(pos)].sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg))


def sig(p, y):
    m = p.notna() & y.notna()
    p, y = p[m], y[m]
    c = np.corrcoef(p, y)[0, 1]
    t = c * np.sqrt((len(p) - 2) / (1 - c * c))
    big = y.abs() >= y.abs().quantile(2 / 3)
    return dict(n=len(p), corr=round(c, 3), t=round(t, 2), auc=round(auc(p, y), 3), hit=round(((p > 0) == (y > 0)).mean(), 3),
                hit_big=round(((p[big] > 0) == (y[big] > 0)).mean(), 3), slope=round(np.polyfit(p, y, 1)[0], 2))


def stats(x: pd.Series) -> dict:
    x = x.dropna()
    t = x.mean() / (x.std(ddof=1) / np.sqrt(len(x)))
    h = len(x) // 2
    th = [a.mean() / (a.std(ddof=1) / np.sqrt(len(a))) for a in (x.iloc[:h], x.iloc[h:])]
    mo = x.groupby(x.index.to_period("M")).sum()
    ex5 = x.drop(x.sort_values().index[-5:])
    return dict(n=len(x), mean=round(x.mean()), t=round(t, 2), ex5_mean=round(ex5.mean()), ex5_sum_k=round(ex5.sum() / 1e3),
                m_pos=int((mo > 0).sum()), m_neg=int((mo < 0).sum()), t_h1=round(th[0], 2), t_h2=round(th[1], 2))


def pnl(q, s0, K):
    return q * (s0 - K * q)


def books(H: pd.DataFrame, yhat: pd.Series, K: float, w: float):
    """Daily PnL of commit book C (hours 06–23, q = 60·clip(ŷ/10)) and overlay Δ = PnL(clip(our + w·C)) − PnL(our)."""
    h = H[H.day.isin(yhat.dropna().index)].copy()
    our = h.our.fillna(0.0).to_numpy()
    s0 = (h.spread + (K * our if h.period.iloc[0] == "live" else 0.0)).to_numpy()  # live: strip our own impact
    qc = CAP * np.clip(h.day.map(yhat).to_numpy() / FS, -1, 1) * ((h.h >= 6) & (h.h <= 23)).to_numpy()
    q = np.clip(our + w * qc, -CAP, CAP)
    ok = np.isfinite(s0)
    h["C"] = np.where(ok, pnl(qc, s0, K), 0.0)
    h["base"] = np.where(ok, pnl(our, s0, K), 0.0)
    h["D"] = np.where(ok, pnl(q, s0, K) - pnl(our, s0, K), 0.0)
    g = h.groupby("day")[["C", "base", "D"]].sum()
    return g


def main():
    D = pd.read_parquet(D_ / "days.parquet")
    H = pd.read_parquet(D_ / "hours.parquet")
    oh = pd.read_parquet(D_ / "ours_hist.parquet").set_index("delivery_utc").our
    m = H.period == "hist"
    H.loc[m, "our"] = H.loc[m, "delivery_utc"].map(oh).fillna(0.0).to_numpy()
    H["day"] = pd.to_datetime(H.day, utc=True)
    D.index = pd.to_datetime(D.index, utc=True)
    ok = D[FULL + ["y"]].notna().all(axis=1) & (D.nsp >= 16) & (D.nsh >= 16)
    dh, dl = D[ok & (D.period == "hist")], D[ok & (D.period == "live")]
    print(f"days: hist {len(dh)} ({dh.index.min().date()}..{dh.index.max().date()}), live {len(dl)} ({dl.index.min().date()}..{dl.index.max().date()})")

    print("\n## univariate corr with y (06–23 mean spread)")
    for c in FULL + ["disp"]:
        print(f"  {c:6s} hist {np.corrcoef(dh[c], dh.y)[0, 1]:+.3f}  live {np.corrcoef(dl[c], dl.y)[0, 1]:+.3f}"
              f"   | corr with |y|: hist {np.corrcoef(dh[c], dh.y.abs())[0, 1]:+.3f} live {np.corrcoef(dl[c], dl.y.abs())[0, 1]:+.3f}")

    P = {}
    for name, cols in (("full", FULL), ("new", NEW), ("naive", NAIVE)):
        P[("hist_wf", name)] = walk(dh, cols)
        P[("live_frozen", name)] = frozen(dh, dl, cols)
        P[("live_wf", name)] = walk(dl, cols)
        P[("hist_rev", name)] = frozen(dl, dh, cols)
    print("\n## coefficients (z-score ridge, fit on all hist / all live)")
    for nm, d in (("hist", dh), ("live", dl)):
        mu, sd, b, c = fit(d[FULL].to_numpy(), d.y.to_numpy())
        print(f"  {nm}: " + "  ".join(f"{k} {v:+.2f}" for k, v in zip(FULL, b)) + f"  const {c:+.2f}")

    print("\n## signal (OOS)")
    for key in ("hist_wf", "live_frozen", "live_wf", "hist_rev"):
        y = (dh if key.startswith("hist") else dl).y
        for name in ("full", "new", "naive"):
            print(f"  {key:12s} {name:6s} {sig(P[(key, name)], y)}")
        print(f"  {key:12s} rawshm {sig((dh if key.startswith('hist') else dl).shm.where(P[(key, 'full')].notna()), y)}")

    print("\n## books (proxy, cap 60). C = commit standalone, D = overlay Δ vs our book; hist = walk-forward OOS, live = frozen")
    res = {}
    for name in ("full", "new", "naive"):
        for w in (0.5, 1.0):
            for K in KS:
                gh = books(H[H.period == "hist"], P[("hist_wf", name)], K, w)
                gl = books(H[H.period == "live"], P[("live_frozen", name)], K, w)
                res[(name, w, K)] = (gh, gl)
                if K == K0 or name == "full":
                    for lab, col in (("C", "C"), ("D", "D")):
                        if lab == "C" and w != 0.5:
                            continue
                        a, b = stats(gh[col]), stats(gl[col])
                        z = (a["t"] + b["t"]) / np.sqrt(2)
                        print(f"  {name:5s} w{w} K{K} {lab}: hist {a}\n{'':24s}live {b}  z {z:+.2f}")
    gh, gl = res[("full", 0.5, K0)]
    print(f"\n  base book proxy mean €/day: hist {gh.base.mean():.0f}, live {gl.base.mean():.0f}")

    # live after the 60 MW cap only (07-31 on), primary model
    gl60 = gl[gl.index >= pd.Timestamp("2025-07-31", tz="UTC")]
    print(f"  live 60 MW era only (n {len(gl60)}): D {stats(gl60.D)}  C {stats(gl60.C)}")
    # live walk-forward variant for D
    glw = books(H[H.period == "live"], P[("live_wf", "full")], K0, 0.5)
    print(f"  live walk-forward full w0.5: D {stats(glw.D)}  C {stats(glw.C)}")
    ghr = books(H[H.period == "hist"], P[("hist_rev", "full")], K0, 0.5)
    print(f"  hist reverse (fit live) full w0.5: D {stats(ghr.D)}  C {stats(ghr.C)}")
    pd.concat({k: v for k, v in (("hist", gh), ("live", gl))}).to_parquet(D_ / "books_primary.parquet")


if __name__ == "__main__":
    main()
