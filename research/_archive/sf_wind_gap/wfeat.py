"""Gate-known hourly wind features + the 5 pre-registered candidate adjustments (PREREG.md).
hist: /tmp/sfrefit2/atlas_frame.parquet (set == hist; same definitions as bot.features runs).
live: provider runs from the gate feed cache /tmp/sfrefit2/feeds_*.json (runs issued <= gate by construction).
-> /tmp/sf_wind_gap_wf.parquet with columns wmean, wdisp, wrev, f1f4 and per-candidate (dS, m) columns."""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT))
from bot import features as F

W = np.array(F.DA_WEIGHTS["wind"])


def live():
    fc = []
    for f in sorted(Path("/tmp/sfrefit2").glob("feeds_*.json")):
        fc += [r for r in json.loads(f.read_text())["fc"] if r["technology"] == "wind"]
    fc = pd.DataFrame(fc).drop_duplicates()
    for c in ("create_date_utc", "value_date_utc"):
        fc[c] = pd.to_datetime(fc[c], utc=True)
    R = F.forecast_runs_hourly(fc)
    l1 = np.column_stack([R[f"wind_{p}_l1"] for p in F.PROVIDERS]); l9 = np.column_stack([R[f"wind_{p}_l9"] for p in F.PROVIDERS])
    X = pd.DataFrame(index=R.index)
    X["wmean"] = l1.mean(1); X["wdisp"] = l1.std(1); X["wrev"] = (l1 - l9) @ W; X["f1f4"] = l1[:, 0] - l1[:, 3]
    return X.dropna()


def hist():
    A = pd.read_parquet("/tmp/sfrefit2/atlas_frame.parquet"); A = A[A.set == "hist"]
    return pd.DataFrame({"wmean": A.wind_mean, "wdisp": A.wind_disp, "wrev": A.wind_rev9_da,
                         "f1f4": A.wind_f1_m_da - A.wind_f4_m_da}, index=A.index)


def trailing_q(x: pd.Series, q: float, days=90) -> pd.Series:
    """Per delivery day D: q-quantile of hourly x over delivery days in [D-days, D-1] (forecasts of those days are
    all issued before D's gate)."""
    d = x.index.floor("D"); out = {}
    ud = d.unique()
    for day in ud:
        m = (d >= day - pd.Timedelta(days=days)) & (d < day)
        out[day] = np.nanquantile(x[m], q) if m.sum() >= 24 * 30 else np.nan
    return pd.Series(d.map(out), index=x.index)


def candidates(X: pd.DataFrame) -> pd.DataFrame:
    p20d = trailing_q(X.wdisp, 0.2); p80w = trailing_q(X.wmean, 0.8)
    C = pd.DataFrame(index=X.index)
    C["W1_dS"] = 2.0 * X.f1f4 / 1000; C["W1_m"] = 1.0
    C["W2_dS"] = 5.0 * X.wrev / 1000; C["W2_m"] = 1.0
    C["W3_dS"] = 0.0; C["W3_m"] = np.where(X.wdisp < p20d, 0.5, 1.0)
    hi = (X.wmean > p80w).to_numpy()
    C["W4_dS"] = np.where(hi, -3.0, 0.0); C["W4_m"] = 1.0
    C["W5_dS"] = 0.0; C["W5_m"] = np.where(hi, 0.5, 1.0)
    return C


if __name__ == "__main__":
    out = []
    for nm, X in (("hist", hist()), ("live", live())):
        X = X[~X.index.duplicated()].sort_index()
        X = X.join(candidates(X)); X["src"] = nm; out.append(X)
        print(nm, len(X), X.index.min(), X.index.max())
        print(X[["wmean", "wdisp", "wrev", "f1f4"]].describe().loc[["mean", "std"]].round(1).to_string())
        print("  active share: W3", (X.W3_m < 1).mean().round(3), "W4/W5", (X.W4_dS != 0).mean().round(3))
    pd.concat(out).to_parquet("/tmp/sf_wind_gap_wf.parquet")
    # parity: live feeds vs atlas live rows on overlap
    A = pd.read_parquet("/tmp/sfrefit2/atlas_frame.parquet"); A = A[A.set == "live"]
    L = out[1].join(A[["wind_mean", "wind_disp", "wind_rev9_da"]], how="inner")
    print("parity vs atlas live (n=%d):" % len(L), *(round(np.corrcoef(L[a], L[b])[0, 1], 4) for a, b in
          (("wmean", "wind_mean"), ("wdisp", "wind_disp"), ("wrev", "wind_rev9_da"))))
