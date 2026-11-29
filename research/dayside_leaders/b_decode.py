"""dayside_leaders step B: (a) skill vs bias of the leaders' implied daily side; (b) walk-forward ridge of the side on
gate-known features. Writes data/dayside_leaders/pred_live.parquet, pred_hist.parquet and research/dayside_leaders/out_b.txt.
Run: nice .venv/bin/python -I research/dayside_leaders/b_decode.py
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DATA = ROOT / "data/dayside_leaders"
from a_data import COMMON, EXTRA, LEADERS  # noqa: E402

LAM = 10.0
LINES: list[str] = []


def P(*a):
    s = " ".join(str(x) for x in a)
    LINES.append(s)
    print(s)


def ct(a, b):
    m = a.notna() & b.notna()
    n = int(m.sum())
    if n < 10:
        return np.nan, np.nan, n
    c = float(np.corrcoef(a[m], b[m])[0, 1])
    return c, c * np.sqrt((n - 2) / max(1e-9, 1 - c * c)), n


def ridge_fit(X, y, w=None):
    mu, sd = X.mean(0), X.std(0) + 1e-9
    Z = (X - mu) / sd
    w = np.ones(len(y)) if w is None else w
    yc = y - np.average(y, weights=w)
    A = (Z * w[:, None]).T @ Z + LAM * np.eye(Z.shape[1]) * w.mean()
    b = np.linalg.solve(A, (Z * w[:, None]).T @ yc)
    return mu, sd, b, np.average(y, weights=w)


def ridge_pred(m, X):
    mu, sd, b, c = m
    return c + ((X - mu) / sd) @ b


def walk_forward(d, feats, target, start=90, step=30):
    good = d[d[feats + [target]].notna().all(axis=1)]
    out = pd.Series(np.nan, index=d.index)
    days = good.index
    for i in range(start, len(days), step):
        tr = good.loc[: days[i - 1]]
        # test = every day with features in the block (target may be NaN on test days: prediction still made)
        hi = days[min(i + step, len(days)) - 1] if i + step < len(days) else d.index.max()
        te = d.loc[days[i]: hi]
        te = te[te[feats].notna().all(axis=1)]
        assert tr.index.max() < te.index.min()  # strictly prior days only
        m = ridge_fit(tr[feats].to_numpy(float), tr[target].to_numpy(float))
        out.loc[te.index] = ridge_pred(m, te[feats].to_numpy(float))
    return out


def main():
    L = pd.read_parquet(DATA / "days_live.parquet")
    H = pd.read_parquet(DATA / "days_hist.parquet").loc["2023-07-01":"2024-12-31"]
    L = L.loc["2025-01-15":]
    L["sfb"] = np.sign(L.fb)
    L["onesided"] = L.regime.isin(["one_sided_buy", "one_sided_sell"])
    keys = list(LEADERS.values())

    P("## (a) skill vs bias of implied daily side L = pnl/full_buy (clipped ±1)")
    for cap in (20, 60):
        X = L[L.cap == cap]
        P(f"\n### cap {cap} MW, n days {len(X)}, one-sided {int(X.onesided.sum())}")
        P("| team | mean L | mean L one-sided | corr(L, sign fb) all (t) | one-sided (t) | hit sign one-sided | "
          "mean |L| | pnl k€ | Σ bias60·fb k€ | Σ (L−bias60)·fb k€ | trend-day pnl k€ | trend skill part k€ |")
        P("|---|---|---|---|---|---|---|---|---|---|---|---|")
        for k in keys + ["us"]:
            col = f"L_{k}"
            pnl = X.our if k == "us" else X[f"pnl_{k}"]
            bias = X[col].shift(1).rolling(60, min_periods=20).mean()  # prior days only
            c, t, n = ct(X[col], X.sfb)
            o = X[X.onesided]
            co, to, no = ct(o[col], o.sfb)
            hit = float((np.sign(o[col]) == o.sfb)[o[col].notna()].mean())
            bpart = (bias * X.fb).sum() / 1e3
            m = bias.notna()
            P(f"| {k} | {X[col].mean():+.3f} | {o[col].mean():+.3f} | {c:+.2f} ({t:+.1f}) | {co:+.2f} ({to:+.1f}) | {hit:.2f} | "
              f"{X[col].abs().mean():.2f} | {pnl.sum()/1e3:.0f} | {bpart:+.0f} | {pnl[m].sum()/1e3 - bpart:+.0f} | "
              f"{pnl[X.onesided].sum()/1e3:.0f} | {(pnl[X.onesided & m] - (bias * X.fb)[X.onesided & m]).sum()/1e3:+.0f} |")
        # month means of L (seasonal bias)
        mo = X.groupby(X.index.strftime("%Y-%m"))[["L", "L_us", "sfb"]].mean().round(2)
        P("monthly mean L (leaders avg), L_us, mean sign(fb):\n" + mo.to_string())
    # inter-leader agreement and with us
    X = L[L.cap == 60]
    P("\ncorr between implied sides (60 MW):\n" + X[[f"L_{k}" for k in keys] + ["L_us", "Lpos_us"]].corr().round(2).to_string())

    P("\n## (b) gate features vs leader side L and day direction y (univariate, in-sample, live 60 MW / all live / history)")
    P("| feature | corr(f, L) 60MW (t) | corr(f, L) all live (t) | corr(f, y) live (t) | corr(f, y) hist (t) | corr(f, L−L_us) 60MW |")
    P("|---|---|---|---|---|---|")
    for f in COMMON + EXTRA:
        a = ct(X[f], X.L); b = ct(L[f], L.L); c = ct(L[f], L.y)
        dd = ct(H[f], H.y) if f in H else (np.nan, np.nan, 0)
        e = ct(X[f], X.L - X.L_us)
        P(f"| {f} | {a[0]:+.2f} ({a[1]:+.1f}) | {b[0]:+.2f} ({b[1]:+.1f}) | {c[0]:+.2f} ({c[1]:+.1f}) | {dd[0]:+.2f} ({dd[1]:+.1f}) | {e[0]:+.2f} |")

    P("\n## (b) walk-forward ridge (λ=10, expanding, refit 30 d, first 90 usable days train-only)")
    L["Lhat"] = walk_forward(L, COMMON, "L")
    L["Lhat_x"] = walk_forward(L, COMMON + EXTRA, "L")
    L["yhat"] = walk_forward(L, COMMON, "y")
    for col in ("Lhat", "Lhat_x", "yhat"):
        for lab, X in (("all live", L), ("60MW", L[L.cap == 60]), ("20MW", L[L.cap == 20])):
            a = ct(X[col], X.L); b = ct(X[col], X.y); o = X[X.onesided & X[col].notna()]
            hit = float((np.sign(o[col]) == o.sfb).mean()) if len(o) else np.nan
            hit_all = float((np.sign(X[col]) == np.sign(X.y))[X[col].notna() & X.y.notna()].mean())
            P(f"{col:7s} {lab:8s} OOS n={b[2]:3d} corr(·,L) {a[0]:+.3f} (t {a[1]:+.2f})  corr(·,y) {b[0]:+.3f} (t {b[1]:+.2f})  "
              f"hit sign y {hit_all:.3f}  hit one-sided {hit:.3f} (n {len(o)})")
        for a_, b_ in (("2025-04-01", "2025-12-31"), ("2026-01-01", "2026-07-31")):
            X = L.loc[a_:b_]
            c = ct(X[col], X.y)
            P(f"   half {a_[:7]}..{b_[:7]}: corr(·,y) {c[0]:+.3f} (t {c[1]:+.2f}) n {c[2]}")
    # frozen model on all live (common features) -> history (leader-free application)
    g = L[L[COMMON + ["L"]].notna().all(axis=1)]
    mL = ridge_fit(g[COMMON].to_numpy(float), g.L.to_numpy(float))
    P("\nfull-live leader model coefs (per sd of feature, share of cap): " + ", ".join(f"{f} {b:+.3f}" for f, b in zip(COMMON, mL[2])) +
      f", const {mL[3]:+.3f}")
    Hok = H[COMMON].notna().all(axis=1)
    H["Lhat"] = np.where(Hok, ridge_pred(mL, H[COMMON].fillna(0).to_numpy(float)), np.nan)
    H["yhat_wf"] = walk_forward(H, COMMON, "y", start=120)
    for col in ("Lhat", "yhat_wf"):
        b = ct(H[col], H.y)
        hit = float((np.sign(H[col]) == np.sign(H.y))[H[col].notna()].mean())
        P(f"history {col:8s} n={b[2]} corr(·,y) {b[0]:+.3f} (t {b[1]:+.2f}) hit sign {hit:.3f}; mean {H[col].mean():+.3f} sd {H[col].std():.3f}")
        for a_, b_ in (("2023-07-01", "2024-03-31"), ("2024-04-01", "2024-12-31")):
            X = H.loc[a_:b_]; c = ct(X[col], X.y)
            P(f"   half {a_[:7]}..{b_[:7]}: corr {c[0]:+.3f} (t {c[1]:+.2f})")
    # residual vs Ŝ: does L̂ add to our own day mean Ŝ?
    for lab, X in (("live", L), ("hist", H)):
        m = X[["Lhat", "y", "shm"]].notna().all(axis=1)
        Z = X[m]
        A = np.column_stack([np.ones(m.sum()), Z.shm, Z.Lhat])
        beta, *_ = np.linalg.lstsq(A, Z.y, rcond=None)
        res = Z.y - A @ beta
        se = np.sqrt(np.diag(np.linalg.inv(A.T @ A)) * res.var(ddof=3))
        P(f"{lab}: y ~ shm + Lhat: b_shm {beta[1]:+.3f} (t {beta[1]/se[1]:+.2f}), b_Lhat {beta[2]:+.2f} (t {beta[2]/se[2]:+.2f}), n {m.sum()}")
    # attribution: leader side-PnL = Σ L·fb split into the gate-predictable part L̂·fb and the residual (L − L̂)·fb
    for lab, X in (("60MW", L[L.cap == 60]), ("60MW one-sided", L[(L.cap == 60) & L.onesided])):
        X = X[X[["L", "Lhat", "fb"]].notna().all(axis=1)]
        tot, pred = (X.L * X.fb).sum(), (X.Lhat * X.fb).sum()
        d = X.Lhat * X.fb
        P(f"attribution {lab} n={len(X)}: Σ L·fb {tot/1e3:+.0f}k, predictable Σ L̂·fb {pred/1e3:+.0f}k "
          f"(t of daily L̂·fb {d.mean()/(d.std()/np.sqrt(len(d))):+.2f}), residual {(tot-pred)/1e3:+.0f}k; "
          f"same with our L_us·fb {(X.L_us*X.fb).sum()/1e3:+.0f}k")
    L[["L", "Lhat", "Lhat_x", "yhat", "y", "cap", "shm"]].to_parquet(DATA / "pred_live.parquet")
    H[["Lhat", "yhat_wf", "y", "shm"]].to_parquet(DATA / "pred_hist.parquet")
    (HERE / "out_b.txt").write_text("\n".join(LINES) + "\n")


if __name__ == "__main__":
    main()
