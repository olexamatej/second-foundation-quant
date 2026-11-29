"""(b) Do forecast features explain realised spread beyond our Ŝ? Per-feature and joint OLS of (s - Ŝ) and of s on [Ŝ, f],
t-stats clustered by day (day-sum residual products). History: rec Ŝ (OOS, 550 d). Live: v2rb_shat log."""
import glob, json, sys
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT))
F = ["solar_lvl","wind_lvl","load_lvl","res_lvl","solar_d9","wind_d9","load_d9","res_d9","solar_d17","wind_d17","load_d17","res_d17","res_dod","res_anom","wind_anom"]

def ols_cl(y, X, day):
    X = np.column_stack([np.ones(len(y)), X]); b, *_ = np.linalg.lstsq(X, y, rcond=None); e = y - X @ b
    XtXi = np.linalg.inv(X.T @ X); S = pd.DataFrame(X * e[:, None]).groupby(day.values if hasattr(day,'values') else day).sum().to_numpy()
    V = XtXi @ (S.T @ S) @ XtXi; return b, b / np.sqrt(np.diag(V))

def load_hist():
    from bot import backtest as bk
    rec = pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(str(ROOT/"runs/research/sizing/rec_*.parquet")))]).drop_duplicates("delivery_utc")
    px = bk.load_prices(bk.newest_archive(bk.DEFAULT_HISTORY)).set_index("delivery_utc")
    d = rec.set_index("delivery_utc")[["s_hat"]].join(px[["spread"]].rename(columns={"spread":"s"}))
    return d.join(pd.read_parquet(ROOT/"data/live_forecasts/hist_feat.parquet")[F])

def load_live():
    sh = {}
    for p in ("/tmp/sfm/v2rb_shat.jsonl", ROOT/"runs/live/v2rb_shat.jsonl"):
        for l in open(p): r = json.loads(l); sh[r["delivery_utc"]] = r["s_hat"]
    sh = pd.Series(sh); sh.index = pd.to_datetime(sh.index, utc=True)
    m = pd.read_json("/tmp/re7/mkt.jsonl", lines=True); m.index = pd.to_datetime(m.delivery_start, utc=True); s = m.spread_eur_mwh
    f4 = pd.read_parquet(ROOT/"research/sf_re_re4/out/feat.parquet"); f4.index = pd.to_datetime(f4.day).dt.tz_localize("UTC") + pd.to_timedelta(f4.h, "h")
    s = s.combine_first(f4.s).rename("s")
    lf = pd.read_parquet(ROOT/"data/live_forecasts/live_feat.parquet")[F]
    return lf.join(s).join(sh.rename("s_hat"))

def report(d, name):
    d = d.dropna(subset=["s"] + F); day = d.index.floor("D").astype(str)
    out = []
    has = d.s_hat.notna().all()
    for f in F:
        z = (d[f] - d[f].mean()) / d[f].std()
        _, t0 = ols_cl(d.s.to_numpy(), z.to_numpy()[:, None], day)           # raw
        row = {"feat": f, "t_raw": t0[1]}
        if has:
            b, t = ols_cl(d.s.to_numpy(), np.column_stack([d.s_hat, z]), day)
            row.update(t_beyond_shat=t[2], coef_per_sd=b[2]); _, tr = ols_cl((d.s - d.s_hat).to_numpy(), z.to_numpy()[:, None], day); row["t_resid"] = tr[1]
        out.append(row)
    r = pd.DataFrame(out).set_index("feat").round(2)
    print(f"== {name}: n_h={len(d)} days={day.nunique()}  corr(s,Ŝ)={d.s.corr(d.s_hat) if has else float('nan'):.3f}"); print(r.to_string())
    return r

if __name__ == "__main__":
    H = load_hist(); L = load_live()
    rh = report(H, "history 2023-07..2024-12 (OOS Ŝ)")
    rl = report(L[L.s_hat.notna()], "live 2025 with Ŝ log (03-15..10-14)")
    rn = report(L[(L.index >= "2025-10-15") & L.s.notna()], "live 2025-10-15..2026-01-07 (no Ŝ: raw only)")
    hn = H[H.index.month.isin([11, 12, 1])]; report(hn, "history Nov-Jan")
    pd.concat({"hist": rh, "live_shat": rl, "live_novjan_raw": rn}, axis=1).to_csv(ROOT/"research/sf_r2_fc/resid.csv")
