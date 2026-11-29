"""Independent check: does the teams' crowd flow move DA and realised on the live market?

Identification: a spread model fitted on the ZERO-TEAM archive (realised − forecast fundamentals → spread). On live days its
residual rS contains everything the teams add. Daily rS (and rD = DA − our logged D̂, rR = rS + rD) is regressed on the
crowd's net flow Fc = (n_full_buy − n_full_sell)·cap, with lag-1 regime controls; the 20 → 60 MW cap change triples Fc
while the regime confound stays in EUR, which separates the two.

Inputs: research/crowd_mech/data/ (fetch.sh: dashboard GET only; vm_*.jsonl = read-only copies of runs/live logs).
  uv run python -I research/crowd_mech/analyze.py
"""
from __future__ import annotations

import glob
import json
from pathlib import Path

import numpy as np
import pandas as pd

D = Path(__file__).resolve().parent / "data"
TECH = ("wind", "solar", "load")


def wx_frame(pattern: str) -> pd.DataFrame:
    rows = {}
    for f in sorted(glob.glob(str(D / pattern))):
        for h in json.load(open(f))["hours"]:
            if h.get("spread_eur_mwh") is None:
                continue
            r = dict(t=h["delivery_utc"], day=h["day"], hour=h["hour"], spread=h["spread_eur_mwh"])
            ok = True
            for k in TECH:
                fc, re = h[k]["da_view"], h[k]["realised"]
                if fc is None or re is None:
                    ok = False
                    break
                r[f"fc_{k}"], r[f"e_{k}"] = fc, re - fc
            th = h["thermal"]
            if not ok or th["announced"] is None or th["available"] is None:
                continue
            r["th_ann"], r["e_th"] = th["announced"], th["available"] - th["announced"]
            rows[r["t"]] = r
    return pd.DataFrame(rows.values())


def mkt_frame(pattern: str) -> pd.DataFrame:
    rows = {}
    for f in sorted(glob.glob(str(D / pattern))):
        for day in json.load(open(f))["days"]:
            for r in day["rows"]:
                if r.get("realised_available") and r.get("day_ahead_price_eur_mwh") is not None:
                    rows[r["delivery_utc"][:19]] = dict(da=r["day_ahead_price_eur_mwh"], rp=r["realised_price_eur_mwh"],
                                                        vol=r.get("day_ahead_volume_mw"))
    m = pd.DataFrame.from_dict(rows, orient="index")
    m.index = pd.to_datetime(m.index, utc=True)
    return m


def design(x: pd.DataFrame) -> np.ndarray:
    """Imbalance features. surplus = wind + solar + thermal − load errors (MW); slope varies with tightness."""
    sur = x.e_wind + x.e_solar + x.e_th - x.e_load
    rl = (x.fc_load - x.fc_wind - x.fc_solar - x.th_ann) / 1000.0  # forecast tightness (GW)
    cols = [np.ones(len(x)), x.e_wind, x.e_solar, x.e_load, x.e_th, sur * rl, sur * rl**2, np.abs(sur), sur * np.abs(sur) / 1e4,
            rl, rl**2]
    H = np.zeros((len(x), 23))
    hh = x.hour.values.astype(int)
    m = hh > 0
    H[np.where(m)[0], hh[m] - 1] = 1
    return np.column_stack(cols + [H])


def ols(X: np.ndarray, y: np.ndarray) -> np.ndarray:
    return np.linalg.lstsq(X, y, rcond=None)[0]


def nw(X: np.ndarray, y: np.ndarray, lags: int = 3) -> tuple[np.ndarray, np.ndarray]:
    """OLS with Newey-West SE (daily series, ordered)."""
    b = ols(X, y)
    e = y - X @ b
    XtXi = np.linalg.pinv(X.T @ X)
    u = X * e[:, None]
    S = u.T @ u
    for L in range(1, lags + 1):
        w = 1 - L / (lags + 1)
        G = u[L:].T @ u[:-L]
        S += w * (G + G.T)
    V = XtXi @ S @ XtXi
    return b, np.sqrt(np.diag(V))


def jl(path: Path) -> list[dict]:
    out = []
    for x in path.read_text().splitlines():
        try:
            out.append(json.loads(x))
        except ValueError:
            pass
    return out


def latest(path: Path, col: str) -> pd.Series:
    d = pd.DataFrame(jl(path))
    d["t"] = pd.to_datetime(d.delivery_utc, utc=True)
    return d.drop_duplicates("t", keep="last").set_index("t")[col]


def own_flow(path: Path) -> pd.Series:
    by = {}
    for r in jl(path):
        if not r.get("voided_by") and (r["day"] not in by or r.get("submitted_utc", "") > by[r["day"]].get("submitted_utc", "")):
            by[r["day"]] = r
    return pd.Series({d: np.mean([(1 if h["side"] == "buy" else -1) * float(h.get("filled") or 0) for h in r["hours"]])
                      for d, r in by.items()})


def teamdays() -> pd.DataFrame:
    rows = []
    for f in sorted(glob.glob(str(D / "teamday_*.json"))):
        d = json.load(open(f))
        if not d.get("complete"):
            continue
        ts = [t for t in d["teams"] if not t.get("is_us")]
        fs = sum(t.get("matches_benchmark") == "full_sell" for t in ts)
        fb = sum(t.get("matches_benchmark") == "full_buy" for t in ts)
        imp = [t["implied_avg_mw"] for t in ts if t.get("implied_avg_mw") is not None]
        rows.append(dict(day=d["day"], cap=d["cap_mw"], n_fs=fs, n_fb=fb, n=len(ts), imp_sum=np.sum(imp) if imp else np.nan,
                         regime=d.get("regime")))
    return pd.DataFrame(rows).set_index("day")


def main() -> None:
    pd.set_option("display.width", 220)
    A = wx_frame("awx_*.json")
    A["year"] = A.day.str[:4]
    y = A.spread.values
    X = design(A)
    b = ols(X, y)
    r2 = 1 - np.var(y - X @ b) / np.var(y)
    tr = A.year == "2023"
    b23 = ols(X[tr.values], y[tr.values])
    e24 = y[~tr.values] - X[~tr.values] @ b23
    print(f"zero-team spread model: n={len(A)}, R² in-sample {r2:.3f}, OOS 2024 (fit 2023) R² {1 - e24.var() / y[~tr.values].var():.3f},"
          f" resid sd {np.std(y - X @ b):.1f}; daily-mean resid sd {pd.Series(y - X @ b).groupby(A.day.values).mean().std():.2f}")
    # archive daily-residual autocorrelation (regime persistence in the model error itself, no teams)
    ad = pd.Series(y - X @ b).groupby(A.day.values).mean()
    print(f"archive daily rS AC1 {ad.autocorr(1):+.2f}, corr(rS_d, sign spread_d−1) "
          f"{np.corrcoef(ad.values[1:], np.sign(A.groupby('day').spread.mean().values[:-1]))[0, 1]:+.3f}")

    L = wx_frame("wx_*.json")
    L["rS"] = L.spread - design(L) @ b
    L["t"] = pd.to_datetime(L.t, utc=True)
    L = L.set_index("t")
    m = mkt_frame("mkt_*.json")
    L = L.join(m, how="left")
    L["d_hat"] = latest(D / "vm_v2rd_dhat.jsonl", "d_hat").reindex(L.index)
    L["rD"] = L.da - L.d_hat
    L["rR"] = L.rS + L.rD
    d = L.groupby("day").agg(spread=("spread", "mean"), rS=("rS", "mean"), rD=("rD", "mean"), rR=("rR", "mean"), da=("da", "mean"),
                             nh=("rS", "size"))
    d = d[d.nh >= 20]
    d["lag_spread"] = d.spread.shift(1)
    d["lag_sign"] = np.sign(d.lag_spread)
    d["lag_rS"] = d.rS.shift(1)
    d = d.join(teamdays(), how="inner").join(own_flow(D / "vm_pnl.jsonl").rename("own"), how="left")
    d["own"] = d.own.fillna(0)
    d["Fc"] = (d.n_fb - d.n_fs) * d.cap
    d["Fall"] = d.imp_sum + d.own
    d["c60"] = (d.cap > 20).astype(float)
    d = d.dropna(subset=["lag_sign"])
    d.to_csv(D / "daily.csv")
    print(f"\nlive days {len(d)} (cap counts {d.cap.value_counts().to_dict()}), mean rS {d.rS.mean():+.2f} ± {d.rS.std() / np.sqrt(len(d)):.2f}")
    g = d.assign(crowd=np.where(d.n_fs >= 3, "sell≥3", np.where(d.n_fb >= 3, "buy≥3", "none"))).groupby(["cap", "crowd"])
    print(g.agg(days=("rS", "size"), n_fs=("n_fs", "mean"), n_fb=("n_fb", "mean"), Fc=("Fc", "mean"), rS=("rS", "mean"),
                rS_se=("rS", lambda x: x.std() / np.sqrt(len(x))), rD=("rD", "mean"), rR=("rR", "mean"),
                lag=("lag_sign", "mean")).round(2).to_string())

    def reg(name: str, sub: pd.DataFrame, ycol: str, xs: list[str]) -> None:
        s = sub.dropna(subset=[ycol] + xs)
        if len(s) < 10:
            return
        Xr = np.column_stack([np.ones(len(s))] + [s[c].values for c in xs])
        bb, se = nw(Xr, s[ycol].values)
        print(f"  {name:28s} {ycol}: n={len(s):3d} " + "  ".join(f"{c} {bb[i + 1]:+.4f}±{se[i + 1]:.4f}" for i, c in enumerate(xs)))

    print("\nregressions (NW SE, lag 3). Physics: rS ~ Fc = −0.0075 (DA only) … −0.027 (DA + realised 0.0195); rD ~ Fc = +0.0075; rR ~ Fc = 0 … −0.0195")
    for cap, s in [("20", d[d.cap == 20]), ("60", d[d.cap == 60]), ("all", d)]:
        for ycol in ("rS", "rD", "rR"):
            reg(f"cap {cap} Fc", s, ycol, ["Fc"])
            reg(f"cap {cap} Fc+lag", s, ycol, ["Fc", "lag_sign", "lag_rS"] + (["c60"] if cap == "all" and d.c60.std() > 0 else []))
            reg(f"cap {cap} Fall+own+lag", s, ycol, ["Fall", "lag_sign", "lag_rS"] + (["c60"] if cap == "all" and d.c60.std() > 0 else []))


if __name__ == "__main__":
    main()


def robustness() -> None:
    """Month FE, per-team counts, block bootstrap, archive placebo, within-day own-position test."""
    d = pd.read_csv(D / "daily.csv", index_col=0)
    d["month"] = d.index.str[:7]
    M = pd.get_dummies(d.month, drop_first=True).values.astype(float)
    for ycol, xs in [("rS", ["Fc"]), ("rS", ["n_fs", "n_fb"]), ("rR", ["Fc"])]:
        s = d.dropna(subset=[ycol, "lag_rS"])
        Ms = pd.get_dummies(s.index.str[:7], drop_first=True).values.astype(float)
        Xr = np.column_stack([np.ones(len(s))] + [s[c].values for c in xs] + [s.lag_sign.values, s.lag_rS.values, Ms])
        bb, se = nw(Xr, s[ycol].values)
        print(f"  month FE {ycol} ~ {'+'.join(xs)}: " + "  ".join(f"{c} {bb[i + 1]:+.4f}±{se[i + 1]:.4f}" for i, c in enumerate(xs)))
    # block bootstrap (10-day blocks) of the rS ~ Fc + lag slope
    s = d.dropna(subset=["rS", "lag_rS"]).reset_index(drop=True)
    rng = np.random.default_rng(0)
    blocks = [s.index[i:i + 10] for i in range(0, len(s), 10)]
    bs = []
    for _ in range(2000):
        idx = np.concatenate([blocks[j] for j in rng.integers(0, len(blocks), len(blocks))])
        x = s.loc[idx]
        bs.append(ols(np.column_stack([np.ones(len(x)), x.Fc, x.lag_sign, x.lag_rS]), x.rS.values)[1])
    print(f"  block bootstrap rS~Fc+lag: 90% CI [{np.percentile(bs, 5):+.4f}, {np.percentile(bs, 95):+.4f}]")

    # archive placebo: a simulated lag-1 crowd (N=5 × 20 MW, full side = sign of D−1 mean spread) in a world with no teams
    A = wx_frame("awx_*.json")
    X = design(A)
    b = ols(X, A.spread.values)
    a = pd.DataFrame({"rS": A.spread.values - X @ b, "day": A.day.values, "sp": A.spread.values}).groupby("day").mean()
    a["lag_sign"] = np.sign(a.sp.shift(1))
    a["lag_rS"] = a.rS.shift(1)
    a = a.dropna()
    a["Fc"] = 5 * 20 * a.lag_sign
    bb, se = nw(np.column_stack([np.ones(len(a)), a.Fc]), a.rS.values)
    print(f"  ARCHIVE placebo (no teams), rS ~ simulated lag-1 crowd Fc: {bb[1]:+.4f} ± {se[1]:.4f}  (confound sign/size)")


def within_day_own() -> None:
    """Hourly rS on OUR signed fill with day fixed effects: the only team flow we observe hour by hour."""
    A = wx_frame("awx_*.json")
    b = ols(design(A), A.spread.values)
    L = wx_frame("wx_*.json")
    L["rS"] = L.spread - design(L) @ b
    rows = []
    for r in jl(D / "vm_pnl.jsonl"):
        if r.get("voided_by"):
            continue
        for h in r["hours"]:
            rows.append(dict(day=r["day"], hour=int(h["hour"]), sub=r.get("submitted_utc", ""),
                             own=(1 if h["side"] == "buy" else -1) * float(h.get("filled") or 0)))
    o = pd.DataFrame(rows).sort_values("sub").drop_duplicates(["day", "hour"], keep="last")
    x = L.merge(o, on=["day", "hour"])
    x["rS_dm"] = x.rS - x.groupby("day").rS.transform("mean")
    x["own_dm"] = x.own - x.groupby("day").own.transform("mean")
    bb = ols(np.column_stack([x.own_dm]), x.rS_dm.values)
    e = x.rS_dm.values - x.own_dm.values * bb[0]
    g = pd.DataFrame({"u": x.own_dm.values * e, "day": x.day.values}).groupby("day").u.sum()
    se = np.sqrt((g**2).sum()) / (x.own_dm**2).sum()
    print(f"  within-day rS ~ own fill (day FE, cluster by day): {bb[0]:+.4f} ± {se:.4f}, n={len(x)} "
          f"(own counts as imbalance ⇒ ≈ −(0.0075+0.0195) = −0.027; own fill chosen on Ŝ, so not clean)")


if __name__ == "__main__" and True:
    print("\nrobustness:")
    robustness()
    within_day_own()
