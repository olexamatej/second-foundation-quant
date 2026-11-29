"""Daily walk-forward refits of the live v2/v2r stack on archive ∪ live rows (PREREG.md arms R1/R2/R4) and the
wind-provider-block residual arm (R3). Gate-legal: for delivery day D only rows with delivery < D−1 12:00 UTC train.

Live rows = sf60_refit2/walk.py live_rows over 2025-01-01..END (rebuilt gate brief + released outcomes).
The fit replicates bot/_v2_core.fitted + bot/_v2r_core.fitted with row weights (weighted mean/std, weighted normal
equations); with all weights 1 and the archive only it reproduces the frozen bot fit (asserted below).

  walk.py rows                 -> /tmp/sfrefit26/live_rows.parquet
  walk.py ARM [ARM ...]        -> /tmp/sfrefit26/arm_<ARM>.parquet  (on = Ŝ_v2r, d_hat per hour)
  ARM ∈ frozen, w1, w2, hl180, wind, prov   (hl180 dropped in PREREG amendment 1; prov = R4')
Run with OMP_NUM_THREADS=1 (BLAS threads oversubscribe the box when arms run in parallel)."""
import sys, time
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "research/sf60_refit2"), str(ROOT / "research/sf_shadow")]
from bot import _v1_core as v1, _v2_core as core, _v2r_core as cr, strategy_v2 as v2  # noqa: E402
import livedata as ld  # noqa: E402
from bot.features import PROVIDERS  # noqa: E402

OUT = Path("/tmp/sfwind180"); OUT.mkdir(exist_ok=True)
D0, SCORE0 = pd.Timestamp("2025-01-01", tz="UTC"), pd.Timestamp("2025-01-10", tz="UTC")
LAM, HL, WIND_MIN_DAYS = v2.LAM, 180.0, 90
PROV_WIN_DAYS, PROV_MIN_DAYS = 180, 60
T_END = int(core.training_arrays()["t"].max()) + 1  # frozen cutoff (archive end)
FROZEN = cr.fitted(T_END, True, LAM)  # the bot's own frozen fit, before any patching


def all_spreads():
    return pd.concat([v1.history_spreads(), ld.live_spreads()[["delivery_utc", "spread"]]], ignore_index=True) \
        .drop_duplicates("delivery_utc", keep="last").sort_values("delivery_utc", ignore_index=True)


def score_days():
    """Days with a full outlook, gate feeds and 24 settled spreads."""
    sp = ld.live_spreads(); n = sp.groupby(sp.delivery_utc.dt.floor("D")).size()
    out = []
    for d in pd.date_range(D0, n.index.max(), freq="D"):
        b = ld.brief(d)
        if n.get(d, 0) == 24 and len(b["outlook"]) == 24 and "_forecasts" in b:
            out.append(d)
    return out


def build_rows():
    allsp = all_spreads(); _, mk, rf = ld.round_data(); out = []
    for day in score_days():
        f = v2.day_frame(ld.brief(day), allsp[allsp.delivery_utc < day - pd.Timedelta(hours=12)])
        f = f.drop(columns=[c for c in f.columns if c.startswith("recent_")]).set_index("delivery_utc")
        for t in f.index:
            m, r = mk.get(t, {}), rf.get(t, {})
            if m.get("realised_available") and r.get("realised_available"):
                f.loc[t, "spread_eur_mwh"] = m["spread_eur_mwh"]
                f.loc[t, "day_ahead_price_eur_mwh"] = m["day_ahead_price_eur_mwh"]
                f.loc[t, "realised_price_eur_mwh"] = m["settlement_price_eur_mwh"]
                for c in ("solar_mw", "wind_mw", "demand_mw", "thermal_available_mw"):
                    f.loc[t, c] = r[c]
        out.append(f)
    lv = pd.concat(out)
    print("live rows", len(lv), "days", len(out), out[0].index[0].date(), out[-1].index[0].date(),
          "outcome", lv.spread_eur_mwh.notna().sum(), "extras nan", lv[list(core.EXTRA_COLS)].isna().any(axis=1).sum())
    lv.to_parquet(OUT / "live_rows.parquet")


# ---------- weighted replica of the bot fit ----------
def wridge(X, y, lam, w):
    sw = w.sum(); mu = w @ X / sw; sd = np.sqrt(w @ (X - mu) ** 2 / sw); sd[sd == 0] = 1.0
    dummy = np.all((X == 0) | (X == 1), axis=0); mu[dummy], sd[dummy] = 0.0, 1.0
    Z = (X - mu) / sd; Zw = Z * w[:, None]
    return np.linalg.solve(Zw.T @ Z + lam * np.eye(Z.shape[1]), Zw.T @ y), mu, sd


def wlstsq(X, y, w):
    r = np.sqrt(w); return np.linalg.lstsq(X * r[:, None], y * r, rcond=None)[0]


def wfit(A, L, tr, w):
    """core.fitted(extras=True) + cr.fitted on rows `tr` with weights w (full-length arrays)."""
    I, E, F, s, d, ww = A["I"][tr], A["E"][tr], A["F"][tr], A["s"][tr], A["d"][tr], w[tr]
    imb = [wridge(I, E[:, k], LAM, ww) for k in range(E.shape[1])]
    c = wlstsq(np.column_stack([np.ones(len(E)), E]), s, ww)
    sst = c[0] + sum(c[k + 1] * v1.ridge_predict(m, I) for k, m in enumerate(imb))
    final = wridge(np.column_stack([F, sst]), s, LAM, ww)
    base = {"imb": imb, "c": c, "final": final, "da": wridge(F, d, LAM, ww), "F_names": A["F_names"], "I_names": A["I_names"]}
    ok = np.isfinite(L[tr]).all(1)
    s0 = v1.ridge_predict(final, np.column_stack([F, sst]))
    g = wlstsq(np.column_stack([np.ones(ok.sum()), L[tr][ok]]), (s - s0)[ok], ww[ok])
    return {"base": base, "gamma": g}


def predict(model, brief, sp):
    day = v2.day_frame(brief, sp)
    lag = cr.lag1_features(sp, day["delivery_utc"].dt.floor("D"))
    lag = day[["delivery_utc"]].merge(lag, on="delivery_utc", how="left")[list(cr.LAG1_COLS)].to_numpy(float)
    assert np.isfinite(lag).all() and all(day[c].notna().all() for c in core.EXTRA_COLS)
    s, dh = core.predict(model["base"], day)
    return pd.DataFrame({"on": s + cr.overlay(model, lag), "d_hat": dh}, index=pd.DatetimeIndex(day.delivery_utc)), day


WIND_COLS = [f"wind_forecaster_{i}{s}" for i in range(1, 5) for s in ("", "_t")]


def prov_shift(A, k, dayf):
    """R4': per tech OLS of e = (actual − DA view)/1000 on [1, (f_p − DA view)/1000, p = 1..4] over rows k (live,
    trailing 180 d, gate-legal); ê' replaces the frozen imbalance ridge's ê inside s_struct, everything else frozen.
    ΔŜ = (β_struct/σ_struct)·Σ_tech c_tech·(ê′ − ê). Zero until ≥ 60 live days."""
    if len(np.unique(A["t"][k] // 864e11)) < PROV_MIN_DAYS:
        return 0.0
    b = FROZEN["base"]; names = b["I_names"]
    Id = core.imbalance_features(core.with_da_view(dayf), [c for c in core.EXTRA_COLS if c in names])
    Id = Id.reindex(columns=names).to_numpy()
    ds = np.zeros(len(Id))
    for j, tech in enumerate(core.TECHS):  # E columns follow core.TARGETS order: solar, wind, load, thermal
        idx = [names.index(f"{tech}_{p}_vs_da") for p in PROVIDERS]
        X = np.column_stack([np.ones(k.sum()), A["I"][k][:, idx]])
        w = np.linalg.lstsq(X, A["E"][k][:, j], rcond=None)[0]
        e_new = w[0] + Id[:, idx] @ w[1:]
        ds += b["c"][j + 1] * (e_new - v1.ridge_predict(b["imb"][j], Id))
    beta, _, sd = b["final"]
    return beta[-1] / sd[-1] * ds


def main(arms):
    lv = pd.read_parquet(OUT / "live_rows.parquet")
    hist = core.history_frame()
    comb = pd.concat([hist, lv[[c for c in lv.columns if c in hist.columns]]]).sort_index()
    comb = comb[~comb.index.duplicated(keep="last")]
    core.history_frame = lambda: comb  # training_arrays / history_lag read it
    A = core.training_arrays.__wrapped__()
    core.training_arrays = lambda: A
    L = cr.history_lag.__wrapped__()
    t, live = A["t"], A["t"] >= D0.value
    print("train rows archive", (~live).sum(), "live", live.sum(), flush=True)
    # replica check: weights 1, archive only == the bot's frozen fit
    rep = wfit(A, L, t < T_END, np.ones(len(t)))
    dmax = max(np.abs(rep["base"]["final"][0] - FROZEN["base"]["final"][0]).max(), np.abs(rep["gamma"] - FROZEN["gamma"]).max(),
               max(np.abs(a[0] - b[0]).max() for a, b in zip(rep["base"]["imb"], FROZEN["base"]["imb"])))
    print(f"replica vs bot frozen fit: max|Δcoef| {dmax:.2e}", flush=True); assert dmax < 1e-8
    allsp = all_spreads()
    days = [d for d in sorted(set(lv.index.floor("D"))) if d >= SCORE0]
    wi = [A["F_names"].index(c) for c in WIND_COLS]
    # frozen Ŝ_v2r on every training row (for the R3 residual)
    I, F = A["I"], A["F"]
    sst = FROZEN["base"]["c"][0] + sum(FROZEN["base"]["c"][k + 1] * v1.ridge_predict(m, I) for k, m in enumerate(FROZEN["base"]["imb"]))
    s_frozen = v1.ridge_predict(FROZEN["base"]["final"], np.column_stack([F, sst])) + cr.overlay(FROZEN, L)
    for arm in arms:
        res, t0 = [], time.time()
        for day in days:
            cut = (day - pd.Timedelta(hours=12)).value
            tr = t < cut
            if arm == "frozen":
                m = FROZEN
            elif arm in ("w1", "w2"):
                w = np.where(live, float(arm[1]), 1.0); m = wfit(A, L, tr, w)
            elif arm == "hl180":
                w = 0.5 ** ((cut - t) / 864e11 / HL); w = w / w[tr].mean(); m = wfit(A, L, tr, w)
            elif arm in ("wind", "prov"):
                m = FROZEN
            p, dayf = predict(m, ld.brief(day), allsp[allsp.delivery_utc < day - pd.Timedelta(hours=12)])
            if arm == "wind":
                k = tr & live & np.isfinite(s_frozen)
                nd = len(np.unique(t[k] // 864e11))
                if nd >= WIND_MIN_DAYS:
                    wb = v1.ridge_fit(F[k][:, wi], (A["s"] - s_frozen)[k], LAM)
                    Fd = v1.features(dayf, v1.providers(dayf.columns))[WIND_COLS].to_numpy()
                    p["on"] = p.on + v1.ridge_predict(wb, Fd)
                    p["wind_beta"] = [wb[0].round(4).tolist()] * len(p)
            if arm == "prov":
                p["on"] = p.on + prov_shift(A, tr & live & (t >= cut - PROV_WIN_DAYS * 864e11), dayf)
            res.append(p)
        S = pd.concat(res)
        S.to_parquet(OUT / f"arm_{arm}.parquet")
        print(arm, "days", len(res), f"{time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    if sys.argv[1] == "rows":
        build_rows()
    else:
        main(sys.argv[1:])
