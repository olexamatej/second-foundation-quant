"""Diagnostic 4: Decisive tests of H1 (Merit-order convexity across 2023-2027), H2 (Solar/wind level/seasonal/horizon bias across 2023-2027),
H3 (Fuel-anchored R_hat & limit-order MM), H4 (Rich gate-legal + price-contingent position reconstruction of EQF & Meow),
and H5 (Thermal outage persistence & provider optimal re-weighting)."""
import glob
import numpy as np
import pandas as pd
from pathlib import Path

ROOT = Path("/home/dev/projects/personal/second-foundation-quant")
DATA = ROOT / "data" / "lead180_runaway"

# --- Load R3 ---
td = pd.read_parquet(DATA / "teams_day.parquet")
hr = pd.read_parquet(DATA / "hours.parquet")
fc = pd.read_parquet(DATA / "forecasts.parquet")
raw = pd.read_parquet(DATA / "r3_analysis_raw.parquet")
hr["day"] = hr["day"].astype(str); td["day"] = td["day"].astype(str); fc["day"] = fc["day"].astype(str)
raw["day"] = pd.to_datetime(raw["delivery_utc"], utc=True).dt.strftime("%Y-%m-%d")
raw["hour"] = raw["hour_utc"].astype(int)

f_piv = fc.pivot_table(index=["day", "hour"], columns=["variable", "provider"], values="forecast")
f_piv.columns = [f"{v}_p{p}" for v, p in f_piv.columns]
dv = fc.groupby(["day", "hour", "variable"])[["da_view", "actual"]].first().unstack("variable")
dv.columns = [f"{c}_{v}" for c, v in dv.columns]
R3 = hr.merge(f_piv.reset_index(), on=["day", "hour"]).merge(dv.reset_index(), on=["day", "hour"])
R3 = R3.merge(raw[["day", "hour", "forecasts.thermal.announced_mw", "forecasts.thermal.available_mw", "market.day_ahead_volume_mw"]], on=["day", "hour"])
R3 = R3.sort_values(["day", "hour"]).reset_index(drop=True)
R3["rl_da"] = (R3["da_view_load"] - R3["da_view_wind"] - R3["da_view_solar"]) / 1000.0
R3["th_ann"] = R3["forecasts.thermal.announced_mw"] / 1000.0
R3["th_err"] = (R3["forecasts.thermal.available_mw"] - R3["forecasts.thermal.announced_mw"]) / 1000.0
R3["err_wind"] = R3["actual_wind"] - R3["da_view_wind"]
R3["err_solar"] = R3["actual_solar"] - R3["da_view_solar"]
R3["err_load"] = R3["actual_load"] - R3["da_view_load"]
R3["month"] = pd.to_datetime(R3["day"]).dt.month
R3["dow"] = pd.to_datetime(R3["day"]).dt.day_of_week
R3["is_run"] = R3["day"] >= "2027-05-15"

# --- Load HIST (2023-24) ---
HIST = pd.read_parquet(ROOT / "data" / "lead180_fund" / "hist_hourly.parquet")
HIST["dt"] = pd.to_datetime(HIST["t"], utc=True)
HIST["day"] = HIST["dt"].dt.strftime("%Y-%m-%d")
HIST["month"] = HIST["dt"].dt.month
HIST["rl_da"] = (HIST["load_view"] - HIST["wind_view"] - HIST["solar_view"]) / 1000.0
HIST["err_wind"] = HIST["wind_real"] - HIST["wind_view"]
HIST["err_solar"] = HIST["solar_real"] - HIST["solar_view"]
HIST["err_load"] = HIST["load_real"] - HIST["load_view"] if "load_real" in HIST.columns else np.nan

# --- Load R2 (2025-26) ---
r2_files = sorted(glob.glob(str(ROOT / "data" / "live180_incr" / "r2_*.csv")))
R2 = pd.concat([pd.read_csv(f) for f in r2_files], ignore_index=True)
print("R2 shape:", R2.shape, "cols sample:", list(R2.columns)[:20])
R2["dt"] = pd.to_datetime(R2["delivery_utc"], utc=True)
R2["day"] = R2["dt"].dt.strftime("%Y-%m-%d")
R2["hour"] = R2["dt"].dt.hour
R2["month"] = R2["dt"].dt.month
R2["spread"] = R2["market.spread_eur_mwh"]
R2["da"] = R2["market.day_ahead_price_eur_mwh"]
R2["realised"] = R2["market.realised_price_eur_mwh"]
R2["rl_da"] = (R2["forecasts.load.da_view_mw"] - R2["forecasts.wind.da_view_mw"] - R2["forecasts.solar.da_view_mw"]) / 1000.0
R2["err_wind"] = R2["forecasts.wind.realised_mw"] - R2["forecasts.wind.da_view_mw"]
R2["err_solar"] = R2["forecasts.solar.realised_mw"] - R2["forecasts.solar.da_view_mw"]
R2["err_load"] = R2["forecasts.load.realised_mw"] - R2["forecasts.load.da_view_mw"]
R2["da_view_solar"] = R2["forecasts.solar.da_view_mw"]
R2["da_view_wind"] = R2["forecasts.wind.da_view_mw"]
R2["th_ann"] = R2["forecasts.thermal.announced_mw"] / 1000.0
R2["th_err"] = (R2["forecasts.thermal.available_mw"] - R2["forecasts.thermal.announced_mw"]) / 1000.0
R2 = R2.drop_duplicates(["day", "hour"]).sort_values(["day", "hour"]).reset_index(drop=True)

# === H1: MERIT-ORDER CONVEXITY (RL_DA BINS) ACROSS HIST, R2, R3-PRE, R3-RUN ===
print("\n=== H1: MEAN SPREAD BY RL_DA BIN ACROSS ALL 4 ERAS ===")
bins = [-20, 0, 3, 5, 7, 9, 11, 13, 15, 17, 30]
out = {}
for name, df in [("HIST(23-24)", HIST), ("R2(25-26)", R2), ("R3_pre", R3[~R3["is_run"]]), ("R3_run", R3[R3["is_run"]])]:
    b = pd.cut(df["rl_da"], bins)
    g = df.groupby(b, observed=False)["spread"].agg(["count", "mean"])
    out[name] = g.apply(lambda r: f"{r['mean']:+5.1f}({int(r['count']):4d})" if r['count']>=10 else "  -       ", axis=1)
print(pd.DataFrame(out).to_string())

# Also check RL_DA - TH_ANN (thermal margin!) across eras!
print("\n=== H1b: MEAN SPREAD BY THERMAL MARGIN (rl_da - th_ann, GW) ===")
for df in [HIST, R2, R3]:
    if "th_ann" not in df.columns:
        df["th_ann"] = df["thermal_ann"] / 1000.0
    df["tg"] = df["rl_da"] - df["th_ann"]
bins_tg = [-60, -35, -30, -25, -20, -15, -10, 10]
out_tg = {}
for name, df in [("HIST(23-24)", HIST), ("R2(25-26)", R2), ("R3_pre", R3[~R3["is_run"]]), ("R3_run", R3[R3["is_run"]])]:
    b = pd.cut(df["tg"], bins_tg)
    g = df.groupby(b, observed=False)["spread"].agg(["count", "mean"])
    out_tg[name] = g.apply(lambda r: f"{r['mean']:+5.1f}({int(r['count']):4d})" if r['count']>=10 else "  -       ", axis=1)
print(pd.DataFrame(out_tg).to_string())

# === H2: SOLAR & WIND FORECAST ERRORS BY LEVEL, MONTH, AND HOUR ACROSS ALL ERAS ===
print("\n=== H2a: MEAN SOLAR ERROR (actual - da_view, MW) BY SOLAR_DA LEVEL (GW) ===")
sbins = [0.1, 2, 5, 8, 11, 14, 17, 30]
out_s = {}
for name, df, scol in [("HIST", HIST, "solar_view"), ("R2", R2, "da_view_solar"), ("R3_pre", R3[~R3["is_run"]], "da_view_solar"), ("R3_run", R3[R3["is_run"]], "da_view_solar")]:
    sub = df[df[scol] > 100]
    b = pd.cut(sub[scol]/1000.0, sbins)
    g = sub.groupby(b, observed=False)["err_solar"].agg(["count", "mean"])
    out_s[name] = g.apply(lambda r: f"{r['mean']:+6.0f}({int(r['count']):4d})" if r['count']>=10 else "  -        ", axis=1)
print(pd.DataFrame(out_s).to_string())

print("\n=== H2b: MEAN SOLAR ERROR (MW, solar>100) BY CALENDAR MONTH ACROSS ERAS ===")
out_sm = {}
for name, df, scol in [("HIST", HIST, "solar_view"), ("R2", R2, "da_view_solar"), ("R3", R3, "da_view_solar")]:
    sub = df[df[scol] > 100]
    out_sm[name] = sub.groupby("month")["err_solar"].mean().round(0)
print(pd.DataFrame(out_sm).to_string())

print("\n=== H2c: MEAN WIND ERROR (MW) BY UTC HOUR BLOCK ACROSS ERAS ===")
out_wh = {}
for name, df in [("HIST", HIST), ("R2", R2), ("R3_pre", R3[~R3["is_run"]]), ("R3_run", R3[R3["is_run"]])]:
    blk = pd.cut(df["hour"], [-1,5,11,17,23], labels=["00-05","06-11","12-17","18-23"])
    out_wh[name] = df.groupby(blk, observed=False)["err_wind"].mean().round(0)
print(pd.DataFrame(out_wh).to_string())

print("\n=== H2d: MEAN WIND ERROR (MW) BY WIND_DA LEVEL (GW) ACROSS ERAS ===")
wbins = [0, 2, 4, 6, 8, 12, 30]
out_wl = {}
for name, df, wcol in [("HIST", HIST, "wind_view"), ("R2", R2, "da_view_wind"), ("R3_pre", R3[~R3["is_run"]], "da_view_wind"), ("R3_run", R3[R3["is_run"]], "da_view_wind")]:
    b = pd.cut(df[wcol]/1000.0, wbins)
    g = df.groupby(b, observed=False)["err_wind"].agg(["count", "mean"])
    out_wl[name] = g.apply(lambda r: f"{r['mean']:+6.0f}({int(r['count']):4d})" if r['count']>=10 else "  -        ", axis=1)
print(pd.DataFrame(out_wl).to_string())

# === H5: THERMAL OUTAGE PERSISTENCE ===
print("\n=== H5: THERMAL OUTAGE PERSISTENCE (th_err = avail - ann) ===")
for name, df in [("R2", R2), ("R3", R3)]:
    d_th = df.groupby("day").agg(th_err=("th_err", "mean"), th_ann=("th_ann", "mean"), sp=("spread", "mean"))
    ac1 = d_th["th_err"].autocorr(1)
    ac2 = d_th["th_err"].autocorr(2)
    ac3 = d_th["th_err"].autocorr(3)
    c_sp = d_th["th_err"].shift(2).corr(d_th["sp"])
    c_ann = d_th["th_ann"].diff().corr(d_th["sp"])
    print(f"  {name}: th_err mean={d_th['th_err'].mean():+.2f} GW, ac1={ac1:+.3f}, ac2={ac2:+.3f}, ac3={ac3:+.3f} | "
          f"corr(th_err[D-2], sp)={c_sp:+.3f}, corr(d_th_ann, sp)={c_ann:+.3f}")

# === H3: FUEL-ANCHORED R_HAT (DA(D-1) IMPLIED MARGINAL COST) + LIMIT-ORDER MM TEST ===
print("\n=== H3: FUEL-ANCHORED R_HAT (DA(D-1) - merit(RL(D-1)) + merit(RL(D))) ===")
# Fit simple merit curve on R2 (completely OOS for R3!)
def merit_X(df):
    rl = df["rl_da"].to_numpy()
    hr_oh = np.eye(24)[df["hour"].to_numpy()]
    return np.column_stack([
        np.ones(len(df)), rl, np.maximum(0, rl-5), np.maximum(0, rl-10), np.maximum(0, rl-15), np.maximum(0, rl-20),
        np.minimum(0, rl), df["th_ann"].to_numpy(), hr_oh
    ])
X_r2 = merit_X(R2); y_r2_r = R2["realised"].to_numpy(); y_r2_d = R2["da"].to_numpy()
ok = np.isfinite(X_r2).all(1) & np.isfinite(y_r2_r) & np.isfinite(y_r2_d)
reg = np.eye(X_r2.shape[1]) * 10.0; reg[0,0] = 0.0
b_r = np.linalg.solve(X_r2[ok].T @ X_r2[ok] + reg, X_r2[ok].T @ y_r2_r[ok])
b_d = np.linalg.solve(X_r2[ok].T @ X_r2[ok] + reg, X_r2[ok].T @ y_r2_d[ok])

X_r3 = merit_X(R3)
R3["merit_r"] = X_r3 @ b_r
R3["merit_d"] = X_r3 @ b_d
# Day-level implied fuel offset from D-1 DA (100% gate-legal!)
R3["da_resid_raw"] = R3["da"] - R3["merit_d"]
fuel_d1 = R3.groupby("day")["da_resid_raw"].median().shift(1)
# Also 7-day rolling median fuel offset from DA(D-1..D-7)
fuel_7d = R3.groupby("day")["da_resid_raw"].median().rolling(7, min_periods=1).median().shift(1)
# Also lag-2 realised residual (R(D-2..D-15) - merit_r)
R3["r_resid_raw"] = R3["realised"] - R3["merit_r"]
r_bias_14 = R3.groupby("day")["r_resid_raw"].mean().rolling(14, min_periods=3).mean().shift(2)

R3["rhat_fuel1"] = R3["merit_r"] + R3["day"].map(fuel_d1)
R3["rhat_fuel7"] = R3["merit_r"] + R3["day"].map(fuel_7d)
R3["rhat_rbias"] = R3["merit_r"] + R3["day"].map(r_bias_14)
# Pure gate-legal spread prediction: merit_r - merit_d! (Notice: does NOT use DA(D)!)
R3["sp_hat_merit"] = R3["merit_r"] - R3["merit_d"]

piv = td.pivot(index="day", columns="team", values="pnl")
eqf = piv["Els Quantre Fantàstics"]; meow = piv["Meow"]; us = piv["bahnaci.cz"]

for col in ["rhat_fuel1", "rhat_fuel7", "rhat_rbias"]:
    diff = R3[col] - R3["da"]
    for wname, m in [("pre", (~R3["is_run"]) & diff.notna()), ("run", R3["is_run"] & diff.notna())]:
        c = diff[m].corr(R3.loc[m, "spread"])
        # Convex MM ladder approximation: q = clip(sign(diff) * max(0, |diff|-10) * 4, -180, 180)
        q = np.clip(np.sign(diff) * np.maximum(0.0, np.abs(diff) - 10.0) * 4.0, -180, 180)
        p_d = (q[m] * R3.loc[m, "spread"]).groupby(R3.loc[m, "day"]).sum()
        print(f"  {col:10s} {wname:3s}: corr(R^-DA,sp)={c:+.3f} | MM_PnL={p_d.mean()/1e3:+6.2f}k (t={p_d.mean()/p_d.std()*np.sqrt(len(p_d)):+5.2f}) | "
              f"corr EQF={p_d.corr(eqf.loc[p_d.index]):+.3f} Meow={p_d.corr(meow.loc[p_d.index]):+.3f} us={p_d.corr(us.loc[p_d.index]):+.3f}")

# Check pure gate-legal sp_hat_merit = merit_r - merit_d!
q_m = np.clip(8.0 * R3["sp_hat_merit"], -180, 180)
p_m = (q_m * R3["spread"]).groupby(R3["day"]).sum()
for wname, idx in [("all", p_m.index), ("pre", p_m.index[p_m.index < "2027-05-15"]), ("run", p_m.index[p_m.index >= "2027-05-15"])]:
    s = p_m.loc[idx]
    print(f"  PureGate(merit_r-merit_d) {wname:3s}: PnL={s.mean()/1e3:+6.2f}k (t={s.mean()/s.std()*np.sqrt(len(s)):+5.2f}) | "
          f"corr EQF={s.corr(eqf.loc[idx]):+.3f} Meow={s.corr(meow.loc[idx]):+.3f} us={s.corr(us.loc[idx]):+.3f}")

# === H4: RICH POSITION RECONSTRUCTION OF EQF & MEOW (WHO WINS OOS R^2?) ===
print("\n=== H4: RICH POSITION RECONSTRUCTION OF EQF & MEOW (5-FOLD CV R^2 ON DAY PNL) ===")
# Build candidate feature sets f_k(d,h), project to day features X_dk = sum_h f_k(d,h) * spread_dh
R3["wind_pmean"] = R3[[f"wind_p{i}" for i in range(1,5)]].mean(1)
R3["solar_pmean"] = R3[[f"solar_p{i}" for i in range(1,5)]].mean(1)
R3["load_pmean"] = R3[[f"load_p{i}" for i in range(1,5)]].mean(1)
R3["wind_dev"] = (R3["wind_pmean"] - R3["da_view_wind"]) / 1000.0
R3["solar_dev"] = (R3["solar_pmean"] - R3["da_view_solar"]) / 1000.0
R3["load_dev"] = (R3["load_pmean"] - R3["da_view_load"]) / 1000.0
R3["da_d1"] = R3.groupby("hour")["da"].shift(1)
R3["da_d1_dm"] = R3["da_d1"] - R3.groupby("day")["da_d1"].transform("mean")
R3["rl_dm"] = R3["rl_da"] - R3.groupby("day")["rl_da"].transform("mean")
R3["sol_gw"] = R3["da_view_solar"] / 1000.0
R3["wnd_gw"] = R3["da_view_wind"] / 1000.0
R3["lod_gw"] = R3["da_view_load"] / 1000.0
R3["sol_day_mean"] = R3.groupby("day")["sol_gw"].transform("mean")
R3["wnd_day_mean"] = R3.groupby("day")["wnd_gw"].transform("mean")
R3["is_wknd"] = (R3["dow"] >= 5).astype(float)
R3["rl_low"] = np.maximum(0.0, 5.0 - R3["rl_da"])
R3["rl_high"] = np.maximum(0.0, R3["rl_da"] - 14.0)
R3["da_minus_rhat"] = R3["da"] - R3["rhat_fuel7"].fillna(R3["da"])
R3["da_minus_dhat"] = R3["da"] - (R3["merit_d"] + R3["day"].map(fuel_7d).fillna(0.0))
R3["neg_da"] = (R3["da"] < 10.0).astype(float)
R3["high_da"] = (R3["da"] > 60.0).astype(float)
# Lag-2 14d hour shape (gate-legal!)
sp_piv = R3.pivot(index="day", columns="hour", values="spread")
sp_rel = sp_piv.sub(sp_piv.mean(axis=1), axis=0)
shape14 = sp_rel.rolling(14, min_periods=5).mean().shift(2)
R3["shape14"] = [shape14.loc[d, h] if d in shape14.index else np.nan for d, h in zip(R3["day"], R3["hour"])]

# Note: "gate" sets vs "price-contingent (uses DA_d)" sets!
feat_sets = {
    "1_const_blocks": ["const", "blk_morn", "blk_sol", "blk_eve", "blk_late"],
    "2_day_fund_lvl": ["const", "sol_day_mean", "wnd_day_mean", "th_ann", "is_wknd"],
    "3_merit_convex": ["const", "rl_da", "rl_low", "rl_high", "rl_dm", "sol_gw", "wnd_gw"],
    "4_prov_devs": ["const", "wind_dev", "solar_dev", "load_dev"],
    "5_da1_shape": ["const", "da_d1", "da_d1_dm", "shape14"],
    "6_all_gate": ["const", "blk_morn", "blk_sol", "blk_eve", "blk_late", "sol_day_mean", "wnd_day_mean", "th_ann", "is_wknd",
                   "rl_da", "rl_low", "rl_high", "sol_gw", "wnd_gw", "wind_dev", "solar_dev", "load_dev", "da_d1_dm", "shape14"],
    "7_LIMIT_ORDER_DA": ["const", "da_minus_rhat", "da_minus_dhat", "neg_da", "high_da"],
    "8_GATE_PLUS_LIMIT": ["const", "blk_morn", "blk_sol", "blk_eve", "blk_late", "sol_day_mean", "wnd_day_mean", "th_ann", "is_wknd",
                          "rl_da", "rl_low", "rl_high", "sol_gw", "wnd_gw", "wind_dev", "solar_dev", "load_dev", "da_d1_dm", "shape14",
                          "da_minus_rhat", "da_minus_dhat", "neg_da", "high_da"],
}
R3["const"] = 1.0
R3["blk_morn"] = R3["hour"].between(6, 9).astype(float)
R3["blk_sol"] = R3["hour"].between(10, 14).astype(float)
R3["blk_eve"] = R3["hour"].between(15, 19).astype(float)
R3["blk_late"] = R3["hour"].between(20, 23).astype(float)

def cv_r2(df_h, cols, y_series, lam=5.0):
    # Compute X_dk = sum_h f_k(d,h) * spread_dh
    X_dict = {}
    for c in cols:
        X_dict[c] = (df_h[c].fillna(0.0) * df_h["spread"]).groupby(df_h["day"]).sum()
    X = pd.DataFrame(X_dict)
    idx = X.index.intersection(y_series.index)
    X = X.loc[idx].to_numpy(float)
    y = y_series.loc[idx].to_numpy(float)
    n = len(y)
    preds = np.zeros(n)
    folds = np.array_split(np.arange(n), 5)
    for f in folds:
        tr = np.setdiff1d(np.arange(n), f)
        mu = X[tr].mean(0); sd = X[tr].std(0); sd[sd < 1e-8] = 1.0
        Xtr = (X[tr] - mu) / sd
        Xte = (X[f] - mu) / sd
        ym = y[tr].mean()
        b = np.linalg.solve(Xtr.T @ Xtr + lam * np.eye(Xtr.shape[1]), Xtr.T @ (y[tr] - ym))
        preds[f] = ym + Xte @ b
    r2 = 1.0 - np.sum((y - preds)**2) / np.sum((y - y.mean())**2)
    return r2, np.corrcoef(y, preds)[0, 1]

for wname, m in [("PRE", ~R3["is_run"]), ("RUN", R3["is_run"])]:
    sub = R3[m]
    print(f"-- {wname} (5-fold contiguous CV R2 / r) --")
    for fname, cols in feat_sets.items():
        r2_e, r_e = cv_r2(sub, cols, eqf)
        r2_m, r_m = cv_r2(sub, cols, meow)
        r2_u, r_u = cv_r2(sub, cols, us)
        print(f"  {fname:20s}: EQF R2={r2_e:+.3f}(r={r_e:+.2f}) | Meow R2={r2_m:+.3f}(r={r_m:+.2f}) | us R2={r2_u:+.3f}(r={r_u:+.2f})")
