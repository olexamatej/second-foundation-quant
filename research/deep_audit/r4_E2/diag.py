"""E2 step 1: does the HB14-anchor residual e = DA_ex_us − (D̂ + h14[hour]) depend on Ŝ, |Ŝ|, sign Ŝ, D-1 crowd net, weekday?
Tuning window only (2025-07-31..2026-04-25) unless argv[1] == 'holdout'. Live hours 06-23.
Inputs: <frame dir>/hours_base.pkl (base = clear of curve without our orders), shat_full.parquet, hours.parquet (crowd, da),
runs/live/v2rd_dhat.jsonl (live D̂). h14 = causal 14-day per-hour mean of DA − D̂ (same rule as sf_r8_hf common.biases).
Run: .venv/bin/python -I research/deep_audit/r4_E2/diag.py [tune|holdout] [frame_dir]"""
import pickle, sys
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))
from common_r8 import biases  # noqa: E402

WIN = sys.argv[1] if len(sys.argv) > 1 else "tune"
FR = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "research/deep_audit/r3_OOS/out"


def frame(fr=FR):
    hb = pickle.load(open(fr / "hours_base.pkl", "rb"))
    X = pd.DataFrame([{k: v for k, v in r.items() if k not in ("p", "S", "D")} for r in hb])
    hrs = pd.read_parquet(fr / "hours.parquet")
    hrs["t"] = pd.to_datetime(hrs.day, utc=True) + pd.to_timedelta(hrs.hour, unit="h")
    da = hrs.set_index("t").da.dropna()
    dh = pd.read_json(ROOT / "runs/live/v2rd_dhat.jsonl", lines=True)
    dh["t"] = pd.to_datetime(dh.delivery_utc, utc=True)
    dh = dh.drop_duplicates("t", keep="last").set_index("t").d_hat
    r = (da - dh.reindex(da.index)).dropna()
    BI = biases(r, sorted(X.day.unique()))
    X["dhat"] = X.t.map(dh)
    X["h14"] = [BI[d]["h14"][h] if np.isfinite(BI[d]["h14"][h]) else BI[d]["g7"] for d, h in zip(X.day, X.hour)]
    X["g7"] = [BI[d]["g7"] for d in X.day]
    X["da"] = X.t.map(da)
    cr = hrs.set_index(["day", "hour"]).crowd
    prev = (pd.to_datetime(X.day) - pd.Timedelta(days=1)).dt.strftime("%Y-%m-%d")
    X["crowd1"] = [cr.get((d, h), np.nan) for d, h in zip(prev, X.hour)]
    cm = hrs.groupby("day").crowd.mean()
    X["crowd1d"] = prev.map(cm).to_numpy()
    X["wd"] = pd.to_datetime(X.day).dt.dayofweek
    X["anc"] = X.dhat + X.h14
    X["e"] = X.base - X.anc          # residual of the ex-us clearing price vs the HB14 anchor
    X["e_da"] = X.da - X.anc         # same with the actual DA (includes our own push)
    return X.dropna(subset=["dhat", "h14", "base"])


class _M: pass


def ols(y, Z, g):
    """OLS with day-clustered SEs (numpy). Returns object with params/tvalues (pd.Series), rsquared, f_pvalue=nan."""
    D = pd.concat([y.rename("_y"), Z, pd.Series(np.asarray(g), index=y.index, name="_g")], axis=1).dropna()
    Xm = np.column_stack([np.ones(len(D)), D[Z.columns].to_numpy(float)]); yy = D["_y"].to_numpy(float)
    XtXi = np.linalg.pinv(Xm.T @ Xm); b = XtXi @ Xm.T @ yy; u = yy - Xm @ b
    meat = np.zeros((Xm.shape[1],) * 2)
    for _, idx in D.groupby("_g").indices.items():
        sc = Xm[idx].T @ u[idx]; meat += np.outer(sc, sc)
    G = D["_g"].nunique(); V = XtXi @ meat @ XtXi * G / max(G - 1, 1)
    m = _M(); names = ["const"] + list(Z.columns)
    m.params = pd.Series(b, names); m.tvalues = pd.Series(b / np.sqrt(np.diag(V)), names)
    m.rsquared = 1 - (u @ u) / ((yy - yy.mean()) @ (yy - yy.mean())); m.f_pvalue = float("nan")
    return m


if __name__ == "__main__":
    X = frame()
    X = X[(X.day <= "2026-04-25")] if WIN == "tune" else X[X.day >= "2026-04-26"]
    print(f"{WIN}: hours {len(X)} days {X.day.nunique()} {X.day.min()}..{X.day.max()}")
    X["S"] = X.s; X["absS"] = X.s.abs(); X["sgn"] = np.sign(X.s)
    g = X.day.astype("category").cat.codes
    for yv in ("e", "e_da"):
        print(f"\n== y = {yv}: mean {X[yv].mean():+.2f} sd {X[yv].std():.1f}")
        for cols in (["S"], ["absS"], ["sgn"], ["S", "absS"], ["crowd1"], ["crowd1d"], ["S", "crowd1"], ["S", "crowd1d"]):
            m = ols(X[yv], X[cols], g)
            print(f"  {'+'.join(cols):14s} " + "  ".join(f"{c} {m.params[c]:+.4f} (t {m.tvalues[c]:+.2f})" for c in cols) + f"  R2 {m.rsquared:.3f}")
        wd = pd.get_dummies(X.wd, prefix="wd", drop_first=True).astype(float)
        m = ols(X[yv], wd, g)
        print("  weekday (vs Mon): " + " ".join(f"{c[-1]}:{m.params[c]:+.1f}({m.tvalues[c]:+.1f})" for c in wd.columns) + f" joint F p {m.f_pvalue:.3f}")
        # by |Ŝ| bucket and side
        b = pd.cut(X.s, [-1e9, -30, -13, -5, 0, 5, 13, 30, 1e9])
        print("  mean y by Ŝ bucket:", X.groupby(b, observed=True)[yv].agg(["mean", "size"]).round(1).to_dict("index"))
        # Ŝ slope by block
        for lo, hi in ((6, 9), (10, 15), (16, 19), (20, 23)):
            Y = X[(X.hour >= lo) & (X.hour <= hi)]
            m = ols(Y[yv], Y[["S"]], Y.day.astype("category").cat.codes)
            print(f"  block {lo:02d}-{hi:02d} slope S {m.params['S']:+.4f} (t {m.tvalues['S']:+.2f}) n {len(Y)}")
        # halves stability
        mid = sorted(X.day.unique())[X.day.nunique() // 2]
        for lab, Y in (("H1", X[X.day < mid]), ("H2", X[X.day >= mid])):
            m = ols(Y[yv], Y[["S"]], Y.day.astype("category").cat.codes)
            print(f"  {lab} slope S {m.params['S']:+.4f} (t {m.tvalues['S']:+.2f})")
    X.to_pickle(f"/tmp/r4_E2/diag_{WIN}.pkl")
