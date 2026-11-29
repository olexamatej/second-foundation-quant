"""Gate-legal hourly forecast features from forecast-run rows (same code for history archive and live backfill).
Runs kept: create <= gate (D-1 12:00). Runs are by lead to gate: r1 = D-1 11:00, r9 = D-1 03:00, r17 = D-2 19:00.
DA view per run = DA_WEIGHTS blend of the 4 forecasters (as bot/features). Outputs data/live_forecasts/{hist,live}_feat.parquet."""
import glob, json, sys
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT))
from bot.features import DA_WEIGHTS, PROVIDERS
OUT = ROOT / "data/live_forecasts"
TECH = ("solar", "wind", "load")

def hourly_runs(fc: pd.DataFrame) -> pd.DataFrame:
    fc = fc.copy()
    for c in ("create_date_utc", "value_date_utc"): fc[c] = pd.to_datetime(fc[c], utc=True)
    fc["t"] = fc.value_date_utc.dt.floor("h")
    day = fc.t.dt.floor("D"); gate = day - pd.Timedelta(hours=12)
    fc = fc[fc.create_date_utc <= gate]
    fc["lead"] = ((gate - fc.create_date_utc).dt.total_seconds() // 3600).astype(int)
    fc = fc[fc.lead.isin([1, 9, 17])]
    w = {(t, p): wt for t in TECH for p, wt in zip(PROVIDERS, DA_WEIGHTS[t])}
    fc["w"] = [w.get(k, np.nan) for k in zip(fc.technology, fc.forecaster)]
    g = fc.groupby(["t", "technology", "lead", "forecaster"]).value_mw.mean().reset_index()
    g["w"] = [w.get(k, np.nan) for k in zip(g.technology, g.forecaster)]
    g["wv"] = g.w * g.value_mw
    b = g.groupby(["t", "technology", "lead"]).apply(lambda x: x.wv.sum() / x.w.sum(), include_groups=False).unstack(["technology", "lead"])
    b.columns = [f"{t}_r{l}" for t, l in b.columns]
    return b.sort_index()

def features(b: pd.DataFrame) -> pd.DataFrame:
    f = pd.DataFrame(index=b.index)
    for r in (1, 9, 17):
        b[f"res_r{r}"] = b[f"load_r{r}"] - b[f"wind_r{r}"] - b[f"solar_r{r}"]
    for t in TECH + ("res",):
        f[f"{t}_lvl"] = b[f"{t}_r1"] / 1000
        f[f"{t}_d9"] = (b[f"{t}_r1"] - b[f"{t}_r9"]) / 1000       # latest vs previous run
        f[f"{t}_d17"] = (b[f"{t}_r1"] - b[f"{t}_r17"]) / 1000     # latest vs D-2 evening run
    # day-over-day: forecast for D vs latest pre-gate forecast for same hour of D-1 (issued D-2 11:00, gate-legal)
    f["res_dod"] = f.res_lvl - f.res_lvl.shift(24, freq="h").reindex(f.index)
    # anomaly vs trailing 7-day same-hour mean of earlier days' forecasts
    piv = f.res_lvl.groupby([f.index.floor("D"), f.index.hour]).first().unstack()
    an = (piv - piv.shift(1).rolling(7, min_periods=3).mean()).stack()
    f["res_anom"] = an.reindex(list(zip(f.index.floor("D"), f.index.hour))).to_numpy()
    f["wind_anom"] = None
    piv = f.wind_lvl.groupby([f.index.floor("D"), f.index.hour]).first().unstack()
    an = (piv - piv.shift(1).rolling(7, min_periods=3).mean()).stack()
    f["wind_anom"] = an.reindex(list(zip(f.index.floor("D"), f.index.hour))).to_numpy().astype(float)
    return f

if __name__ == "__main__":
    which = sys.argv[1]
    if which == "hist":
        fs = sorted(glob.glob(str(ROOT / "data/history/*/forecasts/*.parquet")))
        fc = pd.concat([pd.read_parquet(x) for x in fs])
    else:
        rows, chk = [], []
        for p in sorted(OUT.glob("20*.json")):
            j = json.loads(p.read_text()); rows += j["forecasts"]
            cr = pd.to_datetime(pd.Series([r["create_date_utc"] for r in j["forecasts"]]), utc=True)
            chk.append((j["day"], str(cr.max()), j["gate"], j["dropped_post_gate"][0]))
        pd.DataFrame(chk, columns=["day", "max_issue", "gate", "dropped"]).to_csv(OUT / "issue_check.csv", index=False)
        fc = pd.DataFrame(rows); fc.to_parquet(OUT / "live_runs.parquet")
    b = hourly_runs(fc); f = features(b).join(b)
    f.to_parquet(OUT / f"{which}_feat.parquet"); print(which, f.shape, f.index.min(), f.index.max())
