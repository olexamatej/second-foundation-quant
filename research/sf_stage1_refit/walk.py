"""Stage-1-only online refit: re-fit the per-tech (solar, wind, load) imbalance ridges of the live v2 model daily,
gate-causally, with recency weights on live 2025 rows; c-mapping, thermal ridge, final ridge, DA ridge and the
lag-1 overlay γ stay exactly the frozen live fit (core_r.fitted(t_end_hist, extras=True, LAM)).

Live rows: strategy_v2.day_frame on the rebuilt gate brief (research/sf60_refit2/livedata.py) + realised
fundamentals; a live row enters the day-D fit only if delivery < gate(D) = D−1 12:00 UTC.
Weights: live 0.5^(age_days/HL), archive rows (2023–24) weight A (0 = live only).
Weighted ridge = v1.ridge_fit with weighted mean/sd and Z'WZ + λI (λ = live LAM 50).
Output: /tmp/sfstage1/pred.parquet (per hour: frozen Ŝ, arm Ŝ, frozen/arm e_tech, realised E, spread).
"""
import sys, time
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "research" / "sf60_refit2"))
from bot import _v1_core as v1, _v2_core as core, _v2r_core as cr, strategy_v2 as v2
import livedata as ld

OUT = Path("/tmp/sfstage1"); OUT.mkdir(exist_ok=True)
D0, D_EVAL, D1 = pd.Timestamp("2025-01-01", tz="UTC"), pd.Timestamp("2025-03-15", tz="UTC"), pd.Timestamp("2025-11-21", tz="UTC")
DAYS = pd.date_range(D0, D1, freq="D")
ARMS = [(hl, a) for hl in (21.0, 45.0) for a in (0.0, 0.2)]
TECH_IDX = {"solar": 0, "wind": 1, "load": 2}  # TARGETS order: solar, wind, load, thermal

allsp = pd.concat([v1.history_spreads(), ld.live_spreads()[["delivery_utc", "spread"]]], ignore_index=True)
hist = core.history_frame()
a_hist = core.training_arrays()
t_end = int(a_hist["t"].max()) + 1
FROZEN = cr.fitted(t_end, True, v2.LAM)
base = FROZEN["base"]; I_NAMES = base["I_names"]
print("frozen fit: hist rows", len(a_hist["t"]), "t_end", pd.Timestamp(t_end, tz="UTC"))

# ---- per-day gate frames (prediction inputs) and live training rows ----
_, mk, rf = ld.round_data()
frames, lag_by_day, lv = {}, {}, []
for day in DAYS:
    gate = day - pd.Timedelta(hours=12)
    sp = allsp[allsp.delivery_utc < gate]
    f = v2.day_frame(ld.brief(day), sp)
    if f is None:
        continue
    lag = cr.lag1_features(sp, f["delivery_utc"].dt.floor("D"))
    lag = f[["delivery_utc"]].merge(lag, on="delivery_utc", how="left")[list(cr.LAG1_COLS)].to_numpy(float)
    frames[day], lag_by_day[day] = f, lag
    g = f.drop(columns=[c for c in f.columns if c.startswith("recent_")]).set_index("delivery_utc")
    for t in g.index:
        m, r = mk.get(t, {}), rf.get(t, {})
        if m.get("realised_available") and r.get("realised_available"):
            g.loc[t, "spread_eur_mwh"] = m["spread_eur_mwh"]
            g.loc[t, "day_ahead_price_eur_mwh"] = m["day_ahead_price_eur_mwh"]
            g.loc[t, "realised_price_eur_mwh"] = m["settlement_price_eur_mwh"]
            for c in ("solar_mw", "wind_mw", "demand_mw", "thermal_available_mw"):
                g.loc[t, c] = r[c]
    lv.append(g)
lv = pd.concat(lv)
print("live rows", len(lv), "with outcome", lv.spread_eur_mwh.notna().sum())

# live training arrays (I, E) via the same core.training_arrays code on history ∪ live
comb = pd.concat([hist, lv[[c for c in lv.columns if c in hist.columns]]]).sort_index()
comb = comb[~comb.index.duplicated(keep="last")]
_hf = core.history_frame
core.history_frame = lambda: comb
FULL = core.training_arrays.__wrapped__()
core.history_frame = _hf
cols = [FULL["I_names"].index(n) for n in I_NAMES]
I_all, E_all, T_all = FULL["I"][:, cols], FULL["E"], FULL["t"]
live = T_all >= D0.value
I_L, E_L, T_L = I_all[live], E_all[live], T_all[live]
I_H, E_H = I_all[~live], E_all[~live]
print("train rows hist", (~live).sum(), "live", live.sum())


def wridge(X, y, w, lam):
    sw = w.sum()
    mu = (w[:, None] * X).sum(0) / sw
    sd = np.sqrt((w[:, None] * (X - mu) ** 2).sum(0) / sw)
    sd[sd == 0] = 1.0
    dummy = np.all((X == 0) | (X == 1), axis=0)
    mu[dummy], sd[dummy] = 0.0, 1.0
    Z = (X - mu) / sd
    beta = np.linalg.solve(Z.T @ (w[:, None] * Z) + lam * np.eye(Z.shape[1]), Z.T @ (w * y))
    return beta, mu, sd


def s_hat(imb, F, I, lag):
    s_struct = base["c"][0] + sum(base["c"][k + 1] * v1.ridge_predict(m, I) for k, m in enumerate(imb))
    return v1.ridge_predict(base["final"], np.column_stack([F, s_struct])) + cr.overlay(FROZEN, lag)


rows, t0 = [], time.time()
for day, f in frames.items():
    if day < D_EVAL:
        continue
    gate = (day - pd.Timedelta(hours=12)).value
    I = core.imbalance_features(core.with_da_view(f), list(core.EXTRA_COLS)).reindex(columns=I_NAMES).to_numpy()
    F = v1.features(f, v1.providers(f.columns)).reindex(columns=base["F_names"]).to_numpy()
    if not (np.isfinite(I).all() and np.isfinite(F).all()):
        print("skip", day.date()); continue
    out = pd.DataFrame({"delivery_utc": f["delivery_utc"]})
    out["s_frozen"] = s_hat(base["imb"], F, I, lag_by_day[day])
    for tech, k in TECH_IDX.items():
        out[f"e_{tech}_frozen"] = v1.ridge_predict(base["imb"][k], I)
    tr = T_L < gate
    age = (gate - T_L[tr]) / 86400e9
    for hl, A in ARMS:
        wl = 0.5 ** (age / hl)
        X = np.vstack([I_H, I_L[tr]]) if A else I_L[tr]
        w = np.concatenate([np.full(len(I_H), A), wl]) if A else wl
        imb = list(base["imb"])
        for tech, k in TECH_IDX.items():
            y = np.concatenate([E_H[:, k], E_L[tr, k]]) if A else E_L[tr, k]
            imb[k] = wridge(X, y, w, v2.LAM)
            out[f"e_{tech}_h{hl:.0f}_a{A}"] = v1.ridge_predict(imb[k], I)
        out[f"s_h{hl:.0f}_a{A}"] = s_hat(imb, F, I, lag_by_day[day])
    rows.append(out)
P = pd.concat(rows).set_index("delivery_utc")
# realised imbalances (GW, actual − DA view) for MAE
Edf = pd.DataFrame(E_L[:, :3], columns=[f"E_{t}" for t in TECH_IDX], index=pd.to_datetime(T_L, utc=True))
P = P.join(Edf).join(allsp.drop_duplicates("delivery_utc", keep="last").set_index("delivery_utc").spread)
print("pred days", P.index.floor("D").nunique(), "secs %.0f" % (time.time() - t0))
P.to_parquet(OUT / "pred.parquet")
