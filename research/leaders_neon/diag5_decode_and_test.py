"""Diagnostic 5:
1. Exact coefficient decode of EQF & Meow (which features drive EQF's CV R2 = 0.36 / 0.32?)
2. Comprehensive screen of NEW gate-legal signals across HIST (2023-24), R2 (2025-26), R3_pre, R3_run:
   - Thermal margin / scarcity convexity (tg = rl_da - th_ann)
   - Convexity x provider variance (Jensen's inequality)
   - Nonlinear RL_da & wind_da level & wind horizon drift
   - Intraday ramps (wind/solar/load) & day-over-day forecast jumps (not just midnight!)
   - Optimal provider re-weighting (individual p1..p4)
   - DA(D-1) implied fuel residual & D-1 DA vs D forecast mismatch
   - Weekend x solar/RL interactions
3. Walk-forward nonlinear ML (Ridge + HistGradientBoosting) trained causally on HIST+R2+R3(<=D-2) -> check OOS spread skill & corr with EQF/Meow.
"""
import glob
import numpy as np
import pandas as pd
from pathlib import Path
from sklearn.ensemble import HistGradientBoostingRegressor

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
R3 = R3.merge(raw[["day", "hour", "forecasts.thermal.announced_mw", "forecasts.thermal.available_mw"]], on=["day", "hour"])
R3 = R3.sort_values(["day", "hour"]).reset_index(drop=True)
R3["th_ann"] = R3["forecasts.thermal.announced_mw"] / 1000.0
R3["is_run"] = R3["day"] >= "2027-05-15"

# --- Load HIST (2023-24) ---
HIST = pd.read_parquet(ROOT / "data" / "lead180_fund" / "hist_hourly.parquet")
HIST["dt"] = pd.to_datetime(HIST["t"], utc=True)
HIST["day"] = HIST["dt"].dt.strftime("%Y-%m-%d")
HIST["th_ann"] = HIST["thermal_ann"] / 1000.0
# Map columns to common names
HIST["da_view_wind"] = HIST["wind_view"]
HIST["da_view_solar"] = HIST["solar_view"]
HIST["da_view_load"] = HIST["load_view"]
# Reconstruct p1..p4 from dev_k: note in hist_hourly, wind_devk = c_wind * (p_k - da_view) or MW? Let's check!
print("HIST cols:", list(HIST.columns))

# --- Load R2 (2025-26) ---
r2_files = sorted(glob.glob(str(ROOT / "data" / "live180_incr" / "r2_*.csv")))
R2 = pd.concat([pd.read_csv(f) for f in r2_files], ignore_index=True)
R2["dt"] = pd.to_datetime(R2["delivery_utc"], utc=True)
R2["day"] = R2["dt"].dt.strftime("%Y-%m-%d")
R2["hour"] = R2["dt"].dt.hour
R2["spread"] = R2["market.spread_eur_mwh"]
R2["da"] = R2["market.day_ahead_price_eur_mwh"]
R2["realised"] = R2["market.realised_price_eur_mwh"]
R2["da_view_wind"] = R2["forecasts.wind.da_view_mw"]
R2["da_view_solar"] = R2["forecasts.solar.da_view_mw"]
R2["da_view_load"] = R2["forecasts.load.da_view_mw"]
R2["th_ann"] = R2["forecasts.thermal.announced_mw"] / 1000.0
# Parse forecasters_mw JSON strings in R2!
import json
for v in ["wind", "solar", "load"]:
    col = f"forecasts.{v}.forecasters_mw"
    arr = np.array([json.loads(s) if isinstance(s, str) else [np.nan]*4 for s in R2[col]], dtype=float)
    for p in range(1, 5):
        R2[f"{v}_p{p}"] = arr[:, p-1]
R2 = R2.drop_duplicates(["day", "hour"]).sort_values(["day", "hour"]).reset_index(drop=True)

# Helper to add common gate-legal features to a dataframe (works for R2, R3, and partially HIST)
def add_features(df, has_providers=True, has_da=True):
    df = df.copy().sort_values(["day", "hour"]).reset_index(drop=True)
    dt = pd.to_datetime(df["day"])
    df["dow"] = dt.dt.day_of_week
    df["doy"] = dt.dt.day_of_year
    df["is_wknd"] = (df["dow"] >= 5).astype(float)
    df["w_gw"] = df["da_view_wind"] / 1000.0
    df["s_gw"] = df["da_view_solar"] / 1000.0
    df["l_gw"] = df["da_view_load"] / 1000.0
    df["rl_da"] = df["l_gw"] - df["w_gw"] - df["s_gw"]
    df["tg"] = df["rl_da"] - df["th_ann"]
    # Merit-order nonlinearity / scarcity / low-RL hinges
    df["tg_tight"] = np.maximum(0.0, df["tg"] + 16.0)       # scarcity hockey stick: rl - th > -16 GW
    df["rl_hi"] = np.maximum(0.0, df["rl_da"] - 15.0)       # high RL convexity
    df["rl_lo"] = np.maximum(0.0, 4.0 - df["rl_da"])        # low/neg RL floor convexity
    df["rl_mid"] = np.exp(-0.5 * ((df["rl_da"] - 10.0) / 3.5)**2)
    # Wind level hump (peaks at 5 GW!) & horizon
    df["w_hump"] = np.exp(-0.5 * ((df["w_gw"] - 5.0) / 2.5)**2)
    df["w_hump_hr"] = df["w_hump"] * (df["hour"] / 23.0)
    # Intraday ramps (100% gate-legal: uses D's own 24h forecast curve!)
    df["w_ramp3"] = df.groupby("day")["w_gw"].shift(-3).fillna(df["w_gw"]) - df.groupby("day")["w_gw"].shift(3).fillna(df["w_gw"])
    df["w_ramp_day"] = df.groupby("day")["w_gw"].transform(lambda x: x.iloc[-1] - x.iloc[0])
    df["s_day_mean"] = df.groupby("day")["s_gw"].transform("mean")
    df["w_day_mean"] = df.groupby("day")["w_gw"].transform("mean")
    df["l_day_mean"] = df.groupby("day")["l_gw"].transform("mean")
    df["rl_day_mean"] = df.groupby("day")["rl_da"].transform("mean")
    df["rl_dm"] = df["rl_da"] - df["rl_day_mean"]
    # Day-over-day forecast changes (D vs D-1, 100% gate-legal!)
    df["dw_dod"] = df.groupby("hour")["w_gw"].diff()
    df["ds_dod"] = df.groupby("hour")["s_gw"].diff()
    df["dl_dod"] = df.groupby("hour")["l_gw"].diff()
    df["dth_dod"] = df.groupby("hour")["th_ann"].diff()
    df["drl_dod"] = df.groupby("hour")["rl_da"].diff()
    # Midnight wind jump (D h=0 vs D-1 h=23)
    if has_providers:
        for v in ["wind", "solar", "load"]:
            pcols = [f"{v}_p{i}" for i in range(1, 5)]
            df[f"{v}_pm"] = df[pcols].mean(axis=1)
            df[f"{v}_sd"] = df[pcols].std(axis=1) / 1000.0
            df[f"{v}_deveq"] = (df[f"{v}_pm"] - df[f"da_view_{v}"]) / 1000.0
            for i in range(1, 5):
                df[f"{v}_d{i}"] = (df[f"{v}_p{i}"] - df[f"da_view_{v}"]) / 1000.0
        df["tot_sd"] = np.sqrt(df["wind_sd"]**2 + df["solar_sd"]**2 + df["load_sd"]**2)
        # Jensen's inequality convexity x variance!
        df["jensen_hi"] = df["tg_tight"] * (df["tot_sd"]**2)
        df["jensen_lo"] = df["rl_lo"] * (df["tot_sd"]**2)
        df["jensen_rl_hi"] = df["rl_hi"] * (df["tot_sd"]**2)
        # Midnight jump
        w0 = df.loc[df["hour"]==0].set_index("day")["wind_pm"]
        w23 = df.loc[df["hour"]==23].set_index("day")["wind_pm"].shift(1)
        df["wj_z"] = df["day"].map((w0 - w23 - 300.0) / 2300.0)
    else:
        df["tot_sd"] = np.sqrt((df["wind_sd"]/1000)**2 + (df["solar_sd"]/1000)**2 + (df["load_sd"]/1000)**2)
        df["jensen_hi"] = df["tg_tight"] * (df["tot_sd"]**2)
        df["jensen_lo"] = df["rl_lo"] * (df["tot_sd"]**2)
        df["jensen_rl_hi"] = df["rl_hi"] * (df["tot_sd"]**2)
        df["wind_deveq"] = df["wind_deveq"]
        df["solar_deveq"] = df["solar_deveq"]
        df["load_deveq"] = df["load_deveq"]
    # D-1 DA features
    if has_da:
        df["da_d1"] = df.groupby("hour")["da"].shift(1)
        df["da_d1_dm"] = df["da_d1"] - df.groupby("day")["da_d1"].transform("mean")
        df["da_d1_mean"] = df.groupby("day")["da_d1"].transform("mean")
        df["da_d1_lo"] = np.maximum(0.0, 20.0 - df["da_d1"])
        df["da_d1_hi"] = np.maximum(0.0, df["da_d1"] - 90.0)
    return df

R3 = add_features(R3, has_providers=True, has_da=True)
R2 = add_features(R2, has_providers=True, has_da=True)
HIST = add_features(HIST, has_providers=False, has_da=False)

# === PART 1: EXACT DECODE OF EQF & MEOW POSITION WEIGHTS (6_all_gate) ===
print("\n=== PART 1: EXACT DECODE OF EQF & MEOW (STANDARDIZED MW PER UNIT FEATURE, PRE vs RUN) ===")
piv = td.pivot(index="day", columns="team", values="pnl")
eqf = piv["Els Quantre Fantàstics"]; meow = piv["Meow"]; us = piv["bahnaci.cz"]

R3["const"] = 1.0
R3["blk_morn"] = R3["hour"].between(6, 9).astype(float)
R3["blk_sol"] = R3["hour"].between(10, 14).astype(float)
R3["blk_eve"] = R3["hour"].between(15, 19).astype(float)
R3["blk_late"] = R3["hour"].between(20, 23).astype(float)

decode_feats = [
    "const", "blk_morn", "blk_sol", "blk_eve", "blk_late",
    "s_day_mean", "w_day_mean", "th_ann", "is_wknd",
    "rl_da", "tg_tight", "rl_lo", "s_gw", "w_gw",
    "wind_deveq", "solar_deveq", "load_deveq", "wind_d4", "solar_d1",
    "wj_z", "dw_dod", "ds_dod", "da_d1_dm",
]

def fit_decode(df_h, cols, y_series, lam=10.0):
    # Standardize each feature f_k across hours (except const), then X_dk = sum_h f_k_std * spread
    X_dict = {}
    for c in cols:
        v = df_h[c].fillna(0.0)
        if c != "const":
            sd = v.std()
            v = (v - v.mean()) / (sd if sd > 1e-8 else 1.0)
        X_dict[c] = (v * df_h["spread"]).groupby(df_h["day"]).sum()
    X = pd.DataFrame(X_dict)
    idx = X.index.intersection(y_series.index)
    Xm = X.loc[idx].to_numpy(float)
    y = y_series.loc[idx].to_numpy(float)
    n = len(y)
    # 5-fold CV R2
    preds = np.zeros(n)
    for f in np.array_split(np.arange(n), 5):
        tr = np.setdiff1d(np.arange(n), f)
        reg = np.eye(Xm.shape[1]) * lam
        b = np.linalg.solve(Xm[tr].T @ Xm[tr] + reg, Xm[tr].T @ y[tr])
        preds[f] = Xm[f] @ b
    r2 = 1.0 - np.sum((y - preds)**2) / np.sum((y - y.mean())**2)
    # Full-window OLS/weak-ridge coefficients + HC0-like approx t
    reg_s = np.eye(Xm.shape[1]) * (lam * 0.5)
    XtX_inv = np.linalg.inv(Xm.T @ Xm + reg_s)
    b = XtX_inv @ (Xm.T @ y)
    res = y - Xm @ b
    meat = (Xm * res[:, None]).T @ (Xm * res[:, None])
    se = np.sqrt(np.diag(XtX_inv @ meat @ XtX_inv))
    t = b / np.maximum(se, 1e-9)
    return r2, pd.DataFrame({"mw_per_sd": b, "t": t}, index=cols)

for team_name, yser in [("EQF", eqf), ("Meow", meow)]:
    r2_pre, df_pre = fit_decode(R3[~R3["is_run"]], decode_feats, yser, lam=15.0)
    r2_run, df_run = fit_decode(R3[R3["is_run"]], decode_feats, yser, lam=15.0)
    comb = pd.concat([df_pre.add_suffix("_pre"), df_run.add_suffix("_run")], axis=1)
    # Print features with |t| >= 1.5 in either window
    sig = comb[(comb["t_pre"].abs() >= 1.5) | (comb["t_run"].abs() >= 1.5)]
    print(f"\n-- {team_name}: CV R2 pre={r2_pre:+.3f}, run={r2_run:+.3f} (MW per 1 SD of feature) --")
    print(sig.round(2).to_string())

# === PART 2: MULTI-ERA SCREEN OF ALL NEW GATE-LEGAL SIGNALS (DAY-CLUSTERED t OF corr(feat, spread)) ===
print("\n=== PART 2: MULTI-ERA SCREEN OF GATE-LEGAL SIGNALS (DAY-CLUSTERED t OF unit-z PnL) ===")
screen_feats = [
    "tg", "tg_tight", "rl_hi", "rl_lo", "rl_mid", "rl_dm",
    "jensen_hi", "jensen_lo", "jensen_rl_hi", "tot_sd",
    "w_gw", "w_hump", "w_hump_hr", "s_gw", "l_gw", "th_ann",
    "w_ramp3", "w_ramp_day", "dw_dod", "ds_dod", "dl_dod", "dth_dod", "drl_dod",
    "wind_deveq", "solar_deveq", "load_deveq",
    "wind_d1", "wind_d2", "wind_d3", "wind_d4",
    "solar_d1", "solar_d2", "solar_d3", "solar_d4",
    "load_d1", "load_d2", "load_d3", "load_d4",
    "da_d1", "da_d1_dm", "da_d1_lo", "da_d1_hi",
    "is_wknd",
]

def day_t(df, col):
    if col not in df.columns:
        return np.nan
    x = df[col].to_numpy(float)
    y = df["spread"].to_numpy(float)
    ok = np.isfinite(x) & np.isfinite(y)
    if ok.sum() < 100 or np.std(x[ok]) < 1e-9:
        return np.nan
    z = (x[ok] - np.mean(x[ok])) / np.std(x[ok])
    # Day sum of z * spread
    s = pd.Series(z * y[ok]).groupby(df.loc[ok, "day"].values).sum()
    return float(s.mean() / (s.std() / np.sqrt(len(s)))) if s.std() > 1e-9 else 0.0

rows = []
for f in screen_feats:
    th = day_t(HIST, f)
    tr2 = day_t(R2, f)
    tr3p = day_t(R3[~R3["is_run"]], f)
    tr3r = day_t(R3[R3["is_run"]], f)
    tr3 = day_t(R3, f)
    # Also corr of unit-z day PnL with EQF and Meow in R3_run!
    ce = cm = np.nan
    if f in R3.columns:
        sub = R3[R3["is_run"]]
        x = sub[f].fillna(0.0)
        if x.std() > 1e-9:
            p = ((x - x.mean()) / x.std() * sub["spread"]).groupby(sub["day"]).sum()
            ce = p.corr(eqf.loc[p.index])
            cm = p.corr(meow.loc[p.index])
    rows.append({"feat": f, "t_HIST": th, "t_R2": tr2, "t_R3pre": tr3p, "t_R3run": tr3r, "t_R3all": tr3, "cEQF_r": ce, "cMeow_r": cm})

res_df = pd.DataFrame(rows).set_index("feat")
# Sort by consistency across eras: |t_R3run| or combined z
print(res_df.round(2).to_string())

# === PART 3: WALK-FORWARD NONLINEAR GBDT ON R2 -> OOS R3 (SPREAD & REALISED) ===
print("\n=== PART 3: CAUSAL GBDT TRAINED ON R2 (2025-26) -> PURE OOS ON R3 (2026-27) ===")
ml_feats = [
    "hour", "dow", "is_wknd", "w_gw", "s_gw", "l_gw", "rl_da", "th_ann", "tg",
    "rl_dm", "s_day_mean", "w_day_mean", "w_ramp3", "w_ramp_day", "dw_dod", "ds_dod", "dl_dod", "dth_dod",
    "wind_deveq", "solar_deveq", "load_deveq", "wind_d1", "wind_d2", "wind_d3", "wind_d4",
    "solar_d1", "solar_d2", "solar_d3", "solar_d4", "load_d1", "load_d2", "load_d3", "load_d4",
    "wind_sd", "solar_sd", "load_sd", "da_d1", "da_d1_dm", "da_d1_mean", "wj_z",
]
gbdt_sp = HistGradientBoostingRegressor(max_depth=4, max_iter=100, learning_rate=0.05, min_samples_leaf=50, l2_regularization=10.0, random_state=42)
gbdt_sp.fit(R2[ml_feats], R2["spread"])
pred_sp = gbdt_sp.predict(R3[ml_feats])
R3["pred_sp_gbdt"] = pred_sp
for wname, m in [("all", R3["day"] >= "2026-11-23"), ("pre", ~R3["is_run"]), ("run", R3["is_run"])]:
    sub = R3[m]
    c = np.corrcoef(sub["pred_sp_gbdt"], sub["spread"])[0, 1]
    q = np.clip(4.0 * sub["pred_sp_gbdt"], -180, 180)
    p = (q * sub["spread"]).groupby(sub["day"]).sum()
    print(f"  GBDT(R2->R3) {wname:3s}: corr(pred,sp)={c:+.3f} | PnL={p.mean()/1e3:+6.2f}k (t={p.mean()/p.std()*np.sqrt(len(p)):+5.2f}) | "
          f"corr EQF={p.corr(eqf.loc[p.index]):+.3f} Meow={p.corr(meow.loc[p.index]):+.3f} us={p.corr(us.loc[p.index]):+.3f}")
