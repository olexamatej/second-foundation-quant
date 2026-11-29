"""Which gate-legal fundamental explains leaders' day-level side, beyond our S-hat?

Model: team PnL_d = sum_h q_h s_h. With a day-level position q_d = a + b*x_d,
PnL_d ~= a*S_d + b*(x_d*S_d), S_d = sum of hourly spreads. So regress PnL_d on
[S_d, x_d*S_d] (x standardised) and read b in MW per SD of x (HC1 t).
Also: corr of implied_avg_mw (krejzac, where defined) with x.
"""
import numpy as np
import pandas as pd

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
import sys
ERA = sys.argv[1] if len(sys.argv) > 1 else "r3"
D = pd.read_parquet(ROOT / f"data/lead180_fund/{ERA}_daily.parquet")
if ERA == "r2":  # fill pre-2026-06 S-hat from the recomputed s_final archive (2025-01..2026-02-17)
    _sf = pd.read_parquet(ROOT / "data/shat_full.parquet").groupby("day")["s_final"].mean()
    _sf.index = _sf.index.astype(str)
    D["s_hat"] = D["s_hat"].fillna(_sf.reindex(D.index))
TM = pd.read_parquet(ROOT / "data/lead180_fund/teams_daily.parquet")
LEAD = ["Shift Happens", "Mixstars", "Meow", "Pastikari"]
R2LEAD = ["Els Quantre Fantàstics", "fritezovane opice", "Gaians"]
US = "bahnaci.cz"


def ols(y, X):
    X = np.column_stack(X)
    ok = np.isfinite(y) & np.isfinite(X).all(axis=1)
    y, X = y[ok], X[ok]
    b, *_ = np.linalg.lstsq(X, y, rcond=None)
    e = y - X @ b
    n, k = X.shape
    XtX = np.linalg.inv(X.T @ X)
    V = XtX @ (X.T * e**2) @ X @ XtX * n / (n - k)
    return b, b / np.sqrt(np.diag(V)), 1 - e.var() / y.var()


def feats(d):
    f = pd.DataFrame(index=d.index)
    f["s_hat"] = d.s_hat
    f["nowcast"] = d.nowcast
    for t in ("wind", "solar", "load"):
        for k in range(1, 5):
            f[f"{t}_dev{k}"] = d[f"{t}_dev{k}"]
        f[f"{t}_deveq"] = d[f"{t}_deveq"]
        f[f"{t}_lvl"] = d[f"{t}_view"]
        f[f"{t}_sd"] = d[f"{t}_sd"]
    f["fund_deveq"] = d.wind_deveq + d.solar_deveq + d.load_deveq
    f["thermal_ann"] = d.thermal_ann
    f["resid_load"] = d.load_view - d.wind_view - d.solar_view
    f["net_margin"] = d.thermal_ann - f.resid_load
    f["wind_share"] = d.wind_view / d.load_view
    f["d_hat"] = d.d_hat
    return f


def main():
    d = D[D.S.notna() & (D.n == 24) & D.s_hat.notna()].copy()
    d = d[d[f"pnl:{US}"].notna()]
    F = feats(d)
    Z = (F - F.mean()) / F.std()
    S = d.S.values
    teams = LEAD + R2LEAD + [US]
    d["pnl:LEAD4"] = d[[f"pnl:{t}" for t in LEAD]].mean(axis=1)
    d["pnl:FIELD"] = d[[c for c in d.columns if c.startswith("pnl:") and c != "pnl:LEAD4"]].mean(axis=1)
    teams += ["LEAD4", "FIELD"]
    print(f"days {len(d)}  {d.index.min()}..{d.index.max()}")
    print("\n== univariate: b [MW per SD of x] (t) on x*S, controlling S ==")
    res = {}
    for t in teams:
        y = d[f"pnl:{t}"].values
        a, ta, _ = ols(y, [S])
        res[(t, "_const")] = (a[0], ta[0])
        for c in Z.columns:
            b, tb, r2 = ols(y, [S, Z[c].values * S])
            res[(t, c)] = (b[1], tb[1])
    tab = pd.DataFrame({t: {c: f"{res[(t, c)][0]:+6.1f}({res[(t, c)][1]:+4.1f})" for c in ["_const"] + list(Z.columns)} for t in teams})
    print(tab.to_string())
    print("\n== robust (skill control): b on x*S controlling 1, S, |S|, s_hat*S ==")
    one, absS = np.ones(len(S)), np.abs(S)
    d["pnl:ORACLE_DAY"] = 180 * np.abs(S)
    res3 = {}
    for t in teams + ["ORACLE_DAY"]:
        y = d[f"pnl:{t}"].values
        b0, t0, _ = ols(y, [one, S, absS, Z["s_hat"].values * S])
        res3[(t, "skill|S|")] = (b0[2], t0[2])
        res3[(t, "s_hat")] = (b0[3], t0[3])
        for c in Z.columns:
            if c == "s_hat":
                continue
            b, tb, _ = ols(y, [one, S, absS, Z["s_hat"].values * S, Z[c].values * S])
            res3[(t, c)] = (b[4], tb[4])
    rows3 = ["skill|S|", "s_hat"] + [c for c in Z.columns if c != "s_hat"]
    tab3 = pd.DataFrame({t: {c: f"{res3[(t, c)][0]:+6.1f}({res3[(t, c)][1]:+4.1f})" for c in rows3} for t in teams + ["ORACLE_DAY"]})
    print(tab3.to_string())
    pd.to_pickle(res3, ROOT / f"data/lead180_fund/explain_res3_{ERA}.pkl")
    print("\n== beyond S-hat: b on x*S controlling S and s_hat*S ==")
    res2 = {}
    for t in teams:
        y = d[f"pnl:{t}"].values
        for c in Z.columns:
            if c == "s_hat":
                continue
            b, tb, _ = ols(y, [S, Z["s_hat"].values * S, Z[c].values * S])
            res2[(t, c)] = (b[2], tb[2])
    tab2 = pd.DataFrame({t: {c: f"{res2[(t, c)][0]:+6.1f}({res2[(t, c)][1]:+4.1f})" for c in Z.columns if c != "s_hat"} for t in teams})
    print(tab2.to_string())
    # does x itself predict the spread (day level)?
    print("\n== does x predict day-mean spread (S/24)? slope per SD, t ==")
    y = S / 24
    for c in Z.columns:
        b, tb, r2 = ols(y, [np.ones(len(y)), Z[c].values])
        print(f"  {c:12s} {b[1]:+6.2f} ({tb[1]:+4.1f})  r2 {r2:.3f}")
    # month split for the strongest
    d.to_parquet(ROOT / f"data/lead180_fund/{ERA}_daily_used.parquet")
    F.to_parquet(ROOT / f"data/lead180_fund/{ERA}_feats.parquet")


if __name__ == "__main__":
    main()
