"""dayside2_size step 2: rules M1 / M2 on the per-day base/half books (pre-registered in README.md).

  .venv/bin/python research/dayside2_size/eval.py > research/dayside2_size/out_eval.txt
Read-only, no API.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
COMMON = ["zL7", "zW7", "zS7", "zN7", "zL28", "zW28", "zS28", "zN28", "dW", "dL", "dS",
          "shm", "m010", "r7", "da1", "wkend", "sdoy", "cdoy"]  # research/dayside_leaders/a_data.py
LAM = 10.0


def ridge_fit(X, y):  # research/dayside_leaders/b_decode.py (unweighted)
    mu, sd = X.mean(0), X.std(0) + 1e-9
    Z = (X - mu) / sd
    yc = y - y.mean()
    b = np.linalg.solve(Z.T @ Z + LAM * np.eye(Z.shape[1]), Z.T @ yc)
    return mu, sd, b, y.mean()


def ridge_pred(m, X):
    mu, sd, b, c = m
    return c + ((X - mu) / sd) @ b

OUT = ROOT / "data/dayside2_size"
KS = ("0.0087", "0.0195", "0.028")
ERA60 = "2025-07-31"
EPS = [("2025-07-28", "2025-08-26"), ("2025-10-12", "2025-11-10"), ("2026-01-20", "2026-02-18"), ("2026-04-29", "2026-05-28")]


def wf_embargo(d: pd.DataFrame, feats, target, start, step=30, embargo=2) -> pd.Series:
    """dayside_leaders walk_forward with an embargo: training days ≤ first test day − embargo (y of D−1 is not settled at
    D−1 12:00)."""
    good = d[d[feats + [target]].notna().all(axis=1)]
    out = pd.Series(np.nan, index=d.index)
    days = good.index
    for i in range(start, len(days), step):
        t0 = days[i]
        tr = good[good.index <= t0 - pd.Timedelta(days=embargo)]
        hi = days[i + step - 1] if i + step < len(days) else d.index.max()
        te = d.loc[t0:hi]
        te = te[te[feats].notna().all(axis=1)]
        assert tr.index.max() <= te.index.min() - pd.Timedelta(days=embargo)
        m = ridge_fit(tr[feats].to_numpy(float), tr[target].to_numpy(float))
        out.loc[te.index] = ridge_pred(m, te[feats].to_numpy(float))
    return out


def yfree() -> pd.Series:
    L = pd.read_parquet(OUT / "lf_days_live.parquet").loc["2025-01-15":]
    H = pd.read_parquet(OUT / "lf_days_hist.parquet").loc["2023-01-01":"2024-12-31"]
    yl = wf_embargo(L, COMMON, "y", start=90)
    yh = wf_embargo(H, COMMON, "y", start=120)
    s = pd.concat([yh, yl])
    s.index = s.index.strftime("%Y-%m-%d")
    return s


def tst(y):
    y = np.asarray(y, float)
    return y.mean() / y.std(ddof=1) * np.sqrt(len(y)) if len(y) > 2 and y.std() > 0 else np.nan


def st(x: pd.Series, days: pd.Series) -> dict:
    x = x.reset_index(drop=True); days = days.reset_index(drop=True)
    n = len(x)
    mo = x.groupby(days.str[:7]).sum()
    return {"n": n, "mean": x.mean(), "t": tst(x), "ex5": x.drop(x.nlargest(5).index).mean(),
            "mo+": int((mo > 0).sum()), "mo-": int((mo < 0).sum()), "t_h1": tst(x.iloc[: n // 2]), "t_h2": tst(x.iloc[n // 2:])}


def fmt(d):
    return (f"n {d['n']:3d} Δ {d['mean']:+7.0f} €/d t {d['t']:+5.2f} ex5 {d['ex5']:+7.0f} "
            f"mo +{d['mo+']}/-{d['mo-']} halves t {d['t_h1']:+5.2f} / {d['t_h2']:+5.2f}")


def main():
    days = pd.read_parquet(ROOT / "data/dayside_direction/days.parquet")
    nlr = pd.Series(days.nlr.to_numpy(), index=days.index.strftime("%Y-%m-%d"))
    nlr = nlr[~nlr.index.duplicated(keep="last")]
    yf = yfree()
    Hh = pd.read_parquet(OUT / "hist.parquet")
    Ll = pd.read_parquet(OUT / "live.parquet")
    # continuous |shm| series (hist Ŝ through 2024, live Ŝ after) for the trailing tercile, known to D−2
    shm_all = pd.concat([Hh.set_index("day").m, Ll.set_index("day").m])
    shm_all.index = pd.to_datetime(shm_all.index)
    shm_all = shm_all[~shm_all.index.duplicated(keep="last")].asfreq("D")
    terc = shm_all.abs().shift(2).rolling(365, min_periods=60).quantile(1 / 3)  # value at D uses days ≤ D−2
    terc.index = terc.index.strftime("%Y-%m-%d")

    for label, D, Ks in (("HIST proxy 2023-07..2024-12", Hh[Hh.day >= "2023-07-01"], ("0.0195",)),
                         ("LIVE re-clear 2025-03..2026-07", Ll, KS)):
        D = D.sort_values("day").reset_index(drop=True)
        sp = np.vstack(D.spread.to_numpy())[:, 6:24]
        y = np.nanmean(sp, 1)
        m = D.m.to_numpy()
        wrong = np.sign(m) != np.sign(y)
        nl = D.day.map(nlr).to_numpy(float)
        yh = D.day.map(yf).to_numpy(float)
        tc = D.day.map(terc).to_numpy(float)
        ok1 = np.isfinite(nl) & (nl != 0) & (m != 0)
        M1 = ok1 & (np.sign(m) != np.sign(nl))
        ok2 = np.isfinite(yh) & np.isfinite(tc) & (yh != 0)
        M2 = ok2 & (np.abs(m) < tc) & (np.sign(m) != np.sign(yh))
        print(f"\n== {label}  days {len(D)}  base/d {D['base@' + Ks[0]].mean():+.0f}  P(wrong) {wrong.mean():.3f}")
        print(f"   coverage: nlr {ok1.mean():.2f}, ŷ_free+tercile {ok2.mean():.2f}")
        print(f"   corr(nlr, y) {np.corrcoef(nl[ok1], y[ok1])[0, 1]:+.3f}; corr(ŷ_free, y) {np.corrcoef(yh[ok2], y[ok2])[0, 1]:+.3f}")
        eras = [("all", np.ones(len(D), bool))]
        if label.startswith("LIVE"):
            eras += [("20MW-era", (D.day < ERA60).to_numpy()), ("60MW-era", (D.day >= ERA60).to_numpy())]
            inep = np.zeros(len(D), bool)
            for a, b in EPS:
                inep |= ((D.day >= a) & (D.day <= b)).to_numpy()
        else:
            eras += [("2023H2", (D.day < "2024-01-01").to_numpy()), ("2024", (D.day >= "2024-01-01").to_numpy())]
        for nm, trig in (("M1 nlr-disagree", M1), ("M2 lowS&ŷfree-disagree", M2)):
            elig = ok1 if nm.startswith("M1") else ok2
            print(f"\n  -- {nm}: triggered {trig.mean():.3f} of all days ({trig[elig].mean():.3f} of eligible); "
                  f"P(wrong|trig) {wrong[trig].mean():.3f} vs P(wrong|eligible, not trig) {wrong[elig & ~trig].mean():.3f}; "
                  f"P(trig|wrong, eligible) {trig[elig & wrong].mean():.3f} vs P(trig|right, eligible) {trig[elig & ~wrong].mean():.3f}")
            print(f"     base on triggered days {D['base@' + Ks[0]][trig].mean():+.0f} €/d, untriggered {D['base@' + Ks[0]][~trig].mean():+.0f} €/d")
            for K in Ks:
                dlt = pd.Series(np.where(trig, D[f"half@{K}"] - D[f"base@{K}"], 0.0))
                for en, sel in eras:
                    print(f"     K{K:6s} {en:8s} " + fmt(st(dlt[sel], D.day[sel])))
                if K == "0.0195":
                    print("     months: " + " ".join(f"{k[2:]}:{v / 1e3:+.0f}" for k, v in dlt.groupby(D.day.str[:7]).sum().items()))
                    if label.startswith("LIVE"):
                        print(f"     drawdown episodes ({inep.sum()} d): Δ {dlt[inep].mean():+.0f} €/d (t {tst(dlt[inep]):+.2f}), "
                              f"trig {trig[inep].mean():.2f}; outside ({(~inep).sum()} d): Δ {dlt[~inep].mean():+.0f} €/d "
                              f"(t {tst(dlt[~inep]):+.2f}), trig {trig[~inep].mean():.2f}")
                        for a, b in EPS:
                            s = ((D.day >= a) & (D.day <= b)).to_numpy()
                            print(f"        {a}..{b}: n {s.sum()} trig {trig[s].sum()} ΣΔ {dlt[s].sum() / 1e3:+.0f}k  Σbase {D['base@0.0195'][s].sum() / 1e3:+.0f}k")
                        one = (np.sign(sp) == np.sign(y)[:, None]).mean(1) >= 0.75
                        s = one & wrong
                        print(f"     one-sided & wrong days ({s.sum()}): trig {trig[s].mean():.2f}, ΣΔ {dlt[s].sum() / 1e3:+.0f}k; "
                              f"one-sided & right ({(one & ~wrong).sum()}): trig {trig[one & ~wrong].mean():.2f}, ΣΔ {dlt[one & ~wrong].sum() / 1e3:+.0f}k")


if __name__ == "__main__":
    main()
