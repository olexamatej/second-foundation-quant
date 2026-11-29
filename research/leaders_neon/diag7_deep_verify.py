"""Diagnostic 7:
1. Check wind/load/solar climatology anomalies (do wind & load also regress to mean like solar?)
2. Check per-provider mechanics of Solar Clear-Sky Anomaly and Intraday Wind Ramp (is it 1 provider or all 4?)
3. Check orthogonality of w_ramp3 vs midnight wind jump wj_z AND check TG_tight / WRamp / SolarAnom / LoadAnom
   as INCREMENTS over BOTH R3 live our_net AND R2 logged team.net_energy_mwh (and HIST standalone)!
4. Check full reconstruction of EQF & Meow using our discovered mechanisms + inspect residuals!
5. Check monthly breakdown and stability across every single month of R3 (Nov 2026 .. Sep 2027) and R2 (2025-26) and HIST (2023-24).
"""
import glob, json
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
R3["th_ann"] = R3["forecasts.thermal.announced_mw"] / 1000.0
R3["our_net_f"] = R3["our_net"].fillna(0.0)
R3["is_run"] = R3["day"] >= "2027-05-15"
R3["err_wind"] = R3["actual_wind"] - R3["da_view_wind"]
R3["err_solar"] = R3["actual_solar"] - R3["da_view_solar"]
R3["err_load"] = R3["actual_load"] - R3["da_view_load"]

piv = td.pivot(index="day", columns="team", values="pnl")
eqf = piv["Els Quantre Fantàstics"]; meow = piv["Meow"]; us = piv["bahnaci.cz"]

# --- Load HIST (2023-24) ---
HIST = pd.read_parquet(ROOT / "data" / "lead180_fund" / "hist_hourly.parquet")
HIST["dt"] = pd.to_datetime(HIST["t"], utc=True)
HIST["day"] = HIST["dt"].dt.strftime("%Y-%m-%d")
HIST["th_ann"] = HIST["thermal_ann"] / 1000.0
HIST["da_view_wind"] = HIST["wind_view"]
HIST["da_view_solar"] = HIST["solar_view"]
HIST["da_view_load"] = HIST["load_view"]
HIST["err_wind"] = HIST["wind_real"] - HIST["wind_view"]
HIST["err_solar"] = HIST["solar_real"] - HIST["solar_view"]
HIST["err_load"] = HIST["load_real"] - HIST["load_view"]
HIST = HIST.sort_values(["day", "hour"]).reset_index(drop=True)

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
R2["our_net_f"] = R2["team.net_energy_mwh"].fillna(0.0)
R2["err_wind"] = R2["forecasts.wind.realised_mw"] - R2["forecasts.wind.da_view_mw"]
R2["err_solar"] = R2["forecasts.solar.realised_mw"] - R2["forecasts.solar.da_view_mw"]
R2["err_load"] = R2["forecasts.load.realised_mw"] - R2["forecasts.load.da_view_mw"]
for v in ["wind", "solar", "load"]:
    arr = np.array([json.loads(s) if isinstance(s, str) else [np.nan]*4 for s in R2[f"forecasts.{v}.forecasters_mw"]], dtype=float)
    for p in range(1, 5):
        R2[f"{v}_p{p}"] = arr[:, p-1]
R2 = R2.drop_duplicates(["day", "hour"]).sort_values(["day", "hour"]).reset_index(drop=True)

def prep(df, is_hist=False):
    df = df.copy().sort_values(["day", "hour"]).reset_index(drop=True)
    dt = pd.to_datetime(df["day"])
    df["dow"] = dt.dt.day_of_week
    df["is_wknd"] = (df["dow"] >= 5).astype(int)
    df["w_gw"] = df["da_view_wind"] / 1000.0
    df["s_gw"] = df["da_view_solar"] / 1000.0
    df["l_gw"] = df["da_view_load"] / 1000.0
    df["rl_da"] = df["l_gw"] - df["w_gw"] - df["s_gw"]
    df["tg"] = df["rl_da"] - df["th_ann"]
    # Strictly intraday wind ramp (ZERO cross-midnight overlap!)
    df["w_ramp3"] = df.groupby("day")["w_gw"].shift(-3).fillna(df.groupby("day")["w_gw"].transform("last")) - \
                    df.groupby("day")["w_gw"].shift(3).fillna(df.groupby("day")["w_gw"].transform("first"))
    # Pure centered 3h ramp (only hours 3..20, 0 at edges)
    df["w_ramp3_strict"] = (df.groupby("day")["w_gw"].shift(-3) - df.groupby("day")["w_gw"].shift(3)).fillna(0.0)
    # 2h and 4h intraday wind ramps
    df["w_ramp2_fill"] = df.groupby("day")["w_gw"].shift(-2).fillna(df.groupby("day")["w_gw"].transform("last")) - \
                         df.groupby("day")["w_gw"].shift(2).fillna(df.groupby("day")["w_gw"].transform("first"))
    df["w_ramp4_fill"] = df.groupby("day")["w_gw"].shift(-4).fillna(df.groupby("day")["w_gw"].transform("last")) - \
                         df.groupby("day")["w_gw"].shift(4).fillna(df.groupby("day")["w_gw"].transform("first"))
    # Climatology anomalies (strictly causal trailing 21d, shifted 1d!)
    for col, nm in [("s_gw", "s"), ("w_gw", "w"), ("l_gw", "l")]:
        piv_c = df.pivot(index="day", columns="hour", values=col)
        m21 = piv_c.rolling(21, min_periods=7).mean().shift(1)
        q90 = piv_c.rolling(21, min_periods=7).quantile(0.90).shift(1)
        df = df.merge(m21.stack().rename(f"{nm}_m21").reset_index(), on=["day", "hour"], how="left")
        if nm == "s":
            df = df.merge(q90.stack().rename("s_q90").reset_index(), on=["day", "hour"], how="left")
        df[f"{nm}_anom"] = df[col] - df[f"{nm}_m21"]
    df["s_anom_gated"] = np.where(df["s_q90"] > 1.0, df["s_anom"], 0.0)
    # Weekday-aware load anomaly!
    df["l_anom_wd"] = np.nan
    for wk in [0, 1]:
        sub = df[df["is_wknd"] == wk]
        piv_l = sub.pivot(index="day", columns="hour", values="l_gw")
        m_l = piv_l.rolling(14, min_periods=3).mean().shift(1).stack().rename("lm")
        m_df = sub[["day", "hour"]].merge(m_l.reset_index(), on=["day", "hour"], how="left")
        df.loc[df["is_wknd"] == wk, "l_anom_wd"] = df.loc[df["is_wknd"] == wk, "l_gw"].values - m_df["lm"].values
    # Midnight wind jump (for orthogonality check)
    if not is_hist:
        for v in ["wind", "solar", "load"]:
            df[f"{v}_pm"] = df[[f"{v}_p{i}" for i in range(1,5)]].mean(axis=1)
            df[f"{v}_sd"] = df[[f"{v}_p{i}" for i in range(1,5)]].std(axis=1) / 1000.0
            df[f"{v}_deveq"] = (df[f"{v}_pm"] - df[f"da_view_{v}"]) / 1000.0
        df["tot_sd"] = np.sqrt(df["wind_sd"]**2 + df["solar_sd"]**2 + df["load_sd"]**2)
        w0 = df.loc[df["hour"]==0].set_index("day")["wind_pm"]
        w23 = df.loc[df["hour"]==23].set_index("day")["wind_pm"].shift(1)
        df["wj_z"] = df["day"].map((w0 - w23 - 300.0) / 2300.0)
    else:
        df["tot_sd"] = np.sqrt((df["wind_sd"]/1000)**2 + (df["solar_sd"]/1000)**2 + (df["load_sd"]/1000)**2)
        w0 = df.loc[df["hour"]==0].set_index("day")["da_view_wind"]
        w23 = df.loc[df["hour"]==23].set_index("day")["da_view_wind"].shift(1)
        df["wj_z"] = df["day"].map((w0 - w23 - 300.0) / 2300.0)
    return df

HIST = prep(HIST, is_hist=True)
R2 = prep(R2, is_hist=False)
R3 = prep(R3, is_hist=False)

# === 1. CLIMATOLOGY ANOMALY CHECK (SOLAR, WIND, LOAD) ===
print("=== 1. CLIMATOLOGY ANOMALIES: CORR WITH FORECAST ERROR & DAY-CLUSTERED t ON SPREAD ===")
for feat, err_col in [("s_anom_gated", "err_solar"), ("w_anom", "err_wind"), ("l_anom", "err_load"), ("l_anom_wd", "err_load")]:
    parts = []
    for name, df in [("HIST", HIST), ("R2", R2), ("R3_pre", R3[~R3["is_run"]]), ("R3_run", R3[R3["is_run"]])]:
        x = df[feat]; ok = x.notna() & df["spread"].notna() & df[err_col].notna()
        if feat == "s_anom_gated":
            ok = ok & (df["s_q90"] > 1.0)
        z = (x[ok] - x[ok].mean()) / x[ok].std()
        ds = pd.Series(z.values * df.loc[ok, "spread"].values).groupby(df.loc[ok, "day"].values).sum()
        t = ds.mean() / (ds.std() / np.sqrt(len(ds)))
        ce = np.corrcoef(x[ok], df.loc[ok, err_col])[0, 1]
        parts.append(f"{name}:t={t:+5.2f}(err={ce:+.2f})")
    print(f"  {feat:14s}: " + " | ".join(parts))

# === 2. PER-PROVIDER MECHANICS OF SOLAR CLEAR-SKY ANOMALY & WIND RAMP ===
print("\n=== 2. PER-PROVIDER CORR: (actual - forecast_p) vs s_anom (solar) AND vs w_ramp3 (wind) ===")
for name, df in [("R2", R2), ("R3_pre", R3[~R3["is_run"]]), ("R3_run", R3[R3["is_run"]])]:
    sub_s = df[df["s_q90"] > 3.0]
    s_corrs = [f"p{p}={np.corrcoef(sub_s['s_anom'], sub_s['actual_solar' if 'actual_solar' in sub_s else 'forecasts.solar.realised_mw'] - sub_s[f'solar_p{p}'])[0,1]:+.3f}" for p in range(1,5)]
    w_corrs = [f"p{p}={np.corrcoef(df['w_ramp3'], df['actual_wind' if 'actual_wind' in df else 'forecasts.wind.realised_mw'] - df[f'wind_p{p}'])[0,1]:+.3f}" for p in range(1,5)]
    print(f"  {name:6s} solar_err vs s_anom : " + "  ".join(s_corrs))
    print(f"  {name:6s} wind_err  vs w_ramp3: " + "  ".join(w_corrs))

# === 3. ORTHOGONALITY CHECK: w_ramp3 vs wj_z & TG_tight vs our_net ===
print("\n=== 3. ORTHOGONALITY CHECK ON R3 ===")
print(f"  corr(w_ramp3, wj_z)       = {R3['w_ramp3'].corr(R3['wj_z']):+.3f}")
print(f"  corr(w_ramp3, our_net)    = {R3['w_ramp3'].corr(R3['our_net_f']):+.3f}")
print(f"  corr(tg_tight, our_net)   = {np.maximum(0, R3['tg']+15).corr(R3['our_net_f']):+.3f}")
print(f"  corr(-s_anom, our_net)    = {(-R3['s_anom_gated']).corr(R3['our_net_f']):+.3f}")
print(f"  corr(w_ramp3, tg_tight)   = {R3['w_ramp3'].corr(np.maximum(0, R3['tg']+15)):+.3f}")
# Check w_ramp3 by hour block!
print("  w_ramp3 hourly corr(w_ramp3, spread) by block in R3:")
R3["blk"] = pd.cut(R3["hour"], [-1,5,11,17,23], labels=["00-05","06-11","12-17","18-23"])
for b, g in R3.groupby("blk", observed=False):
    print(f"    {b}: corr(w_ramp3, sp)={g['w_ramp3'].corr(g['spread']):+.3f}, corr(w_ramp3, c_wind)={g['w_ramp3'].corr(g['c_wind']):+.3f}, corr(w_ramp3, c_res)={g['w_ramp3'].corr(g['c_residual']):+.3f}")

# === 4. FULL INCREMENT TABLE (R3 over our_net, R2 over our_net at 60 MW cap, HIST standalone) ===
print("\n=== 4. INCREMENT OVER LIVE BOOK (R3 cap 180, R2 cap 60 over logged r2 our_net, HIST standalone) ===")
def full_eval(dq3, dq2, dqh, name, cap2=60.0):
    # R3 increment
    q0 = R3["our_net_f"].to_numpy(float)
    q1 = np.clip(q0 + dq3, -180.0, 180.0)
    dq = q1 - q0
    sp = R3["spread"].to_numpy(float)
    days = R3["day"].values
    d195 = pd.Series(dq * sp - 0.0195 * dq * (q0 + dq)).groupby(days).sum()
    d030 = pd.Series(dq * sp - 0.0300 * dq * (q0 + dq)).groupby(days).sum()
    t195 = d195.mean() / (d195.std() / np.sqrt(len(d195)))
    t030 = d030.mean() / (d030.std() / np.sqrt(len(d030)))
    h1, h2 = d195.iloc[:150].mean(), d195.iloc[150:].mean()
    l60 = d195.iloc[-60:]
    l60_t = l60.mean() / (l60.std() / np.sqrt(len(l60)))
    run = d195.loc[d195.index >= "2027-05-15"]
    run_t = run.mean() / (run.std() / np.sqrt(len(run)))
    ex5 = d195.sort_values().iloc[:-5].mean()
    worst = d195.min()
    # R2 increment over logged 60 MW book (scaled by 1/3 for 60 MW cap!)
    q0_2 = R2["our_net_f"].to_numpy(float)
    q1_2 = np.clip(q0_2 + dq2 * (cap2 / 180.0), -cap2, cap2)
    dq_2 = q1_2 - q0_2
    d2 = pd.Series(dq_2 * R2["spread"].to_numpy(float) - 0.0195 * dq_2 * (q0_2 + dq_2)).groupby(R2["day"].values).sum()
    t2 = d2.mean() / (d2.std() / np.sqrt(len(d2)))
    # HIST standalone (cap 180, K=0.0195)
    qh = np.clip(dqh, -180.0, 180.0)
    dh = pd.Series(qh * HIST["spread"].to_numpy(float) - 0.0195 * qh**2).groupby(HIST["day"].values).sum()
    th = dh.mean() / (dh.std() / np.sqrt(len(dh)))
    # Combined z (Stouffer of HIST, R2_incr, R3_incr)
    z_all = (th + t2 + t195) / np.sqrt(3.0)
    print(f"{name:26s} | R3(.0195):{d195.mean():+6.0f}(t={t195:+4.2f}) | R3(.03):{d030.mean():+6.0f}(t={t030:+4.2f}) | "
          f"H1/H2:{h1:+5.0f}/{h2:+5.0f} | L60:{l60.mean():+5.0f}(t={l60_t:+4.2f}) | run:{run.mean():+5.0f}(t={run_t:+4.2f}) | "
          f"ex5:{ex5:+5.0f} | min:{worst/1e3:+5.1f}k | R2i:{d2.mean():+4.0f}(t={t2:+4.2f}) | H:{dh.mean():+5.0f}(t={th:+4.2f}) | z3={z_all:+4.2f}")
    return d195

# Evaluate clean, low-parameter candidates
c_tg = lambda df: np.clip(35.0 * np.maximum(0.0, df["tg"].to_numpy() + 15.0), 0.0, 80.0)
c_tg2 = lambda df: np.clip(25.0 * np.maximum(0.0, df["tg"].to_numpy() + 15.5), 0.0, 70.0)
c_jens = lambda df: np.clip(15.0 * np.maximum(0.0, df["tg"].to_numpy() + 16.0) * (df["tot_sd"].to_numpy()**2), 0.0, 80.0)
c_wr = lambda df: np.clip(12.0 * df["w_ramp3"].fillna(0.0).to_numpy(), -50.0, 50.0)
c_wr_s = lambda df: np.clip(15.0 * df["w_ramp3_strict"].fillna(0.0).to_numpy(), -50.0, 50.0)
c_sa = lambda df: np.clip(-8.0 * df["s_anom_gated"].fillna(0.0).to_numpy(), -50.0, 50.0)
c_wa = lambda df: np.clip(-6.0 * df["w_anom"].fillna(0.0).to_numpy(), -50.0, 50.0)
c_la = lambda df: np.clip(15.0 * df["l_anom_wd"].fillna(0.0).to_numpy(), -50.0, 50.0)

d_tg = full_eval(c_tg(R3), c_tg(R2), c_tg(HIST), "1_TG_tight(>-15,g35)")
d_tg2 = full_eval(c_tg2(R3), c_tg2(R2), c_tg2(HIST), "2_TG_tight(>-15.5,g25)")
d_jens = full_eval(c_jens(R3), c_jens(R2), c_jens(HIST), "3_Jensen_TG_var(g15)")
d_wr = full_eval(c_wr(R3), c_wr(R2), c_wr(HIST), "4_WRamp3_fill(g12)")
d_wrs = full_eval(c_wr_s(R3), c_wr_s(R2), c_wr_s(HIST), "5_WRamp3_strict(g15)")
d_sa = full_eval(c_sa(R3), c_sa(R2), c_sa(HIST), "6_SolarAnom(-s,g8)")
d_wa = full_eval(c_wa(R3), c_wa(R2), c_wa(HIST), "7_WindAnom(-w,g6)")
d_la = full_eval(c_la(R3), c_la(R2), c_la(HIST), "8_LoadAnomWD(+l,g15)")
d_c1 = full_eval(c_tg(R3)+c_wr(R3), c_tg(R2)+c_wr(R2), c_tg(HIST)+c_wr(HIST), "9_COMBO(TG+WRamp3)")
d_c2 = full_eval(c_tg(R3)+c_wr(R3)+c_sa(R3), c_tg(R2)+c_wr(R2)+c_sa(R2), c_tg(HIST)+c_wr(HIST)+c_sa(HIST), "10_COMBO(TG+WR+SolAnom)")

# Monthly breakdown of top candidates on R3!
print("\n=== 5. MONTHLY R3 INCREMENT BREAKDOWN (EUR/d, K=0.0195) ===")
df_m = pd.DataFrame({
    "TG_tight": d_tg,
    "Jensen": d_jens,
    "WRamp3": d_wr,
    "SolAnom": d_sa,
    "TG+WR": d_c1,
    "TG+WR+SA": d_c2,
})
df_m["ym"] = df_m.index.str[:7]
print(df_m.groupby("ym").mean().round(0).to_string())

# === 6. HOW MUCH OF EQF & MEOW DO OUR DISCOVERED MECHANISMS EXPLAIN? ===
print("\n=== 6. EXPLAINING EQF & MEOW WITH OUR DISCOVERED MECHANISMS ===")
# Test causal/simple mechanical proxies for EQF & Meow
# EQF proxy: -s_anom (clear sky solar mean reversion) + -wind_deveq (provider re-weighting) + midday long / night short
R3["eqf_solar_anom"] = np.clip(-20.0 * R3["s_anom_gated"].fillna(0.0), -180, 180)
R3["eqf_wdev"] = np.clip(-40.0 * R3["wind_deveq"].fillna(0.0), -180, 180)
R3["meow_sd1"] = np.clip(-40.0 * ((R3["solar_p1"] - R3["da_view_solar"])/1000.0).fillna(0.0), -180, 180)
R3["meow_tg"] = c_tg(R3)
R3["meow_wj"] = np.clip(40.0 * R3["wj_z"].fillna(0.0), -180, 180)

# Regress EQF and Meow day PnL in RUN on the daily PnLs of these interpretable mechanisms (5-fold CV R2!)
comps = {}
for col in ["eqf_solar_anom", "eqf_wdev", "meow_sd1", "meow_tg", "meow_wj"]:
    comps[col] = (R3[col] * R3["spread"]).groupby(R3["day"]).sum()
# Also add unit block spreads (night, solar) and shape14
comps["blk_sol"] = (R3["hour"].between(10, 14).astype(float) * R3["spread"]).groupby(R3["day"]).sum()
comps["blk_ngt"] = (R3["hour"].between(0, 5).astype(float) * R3["spread"]).groupby(R3["day"]).sum()
C = pd.DataFrame(comps)
for wname, m in [("PRE", C.index < "2027-05-15"), ("RUN", C.index >= "2027-05-15")]:
    Cw = C.loc[m]
    for tname, y in [("EQF", eqf.loc[m]), ("Meow", meow.loc[m])]:
        # Print single-factor correlations + multi-factor 5-fold CV R2
        corrs = Cw.apply(lambda s: s.corr(y))
        X = Cw.to_numpy(float); yv = y.to_numpy(float)
        preds = np.zeros(len(yv))
        for f in np.array_split(np.arange(len(yv)), 5):
            tr = np.setdiff1d(np.arange(len(yv)), f)
            mu = X[tr].mean(0); sd = X[tr].std(0); sd[sd<1e-8] = 1.0
            Xtr = (X[tr]-mu)/sd; Xte = (X[f]-mu)/sd
            b = np.linalg.solve(Xtr.T@Xtr + 5.0*np.eye(Xtr.shape[1]), Xtr.T@(yv[tr]-yv[tr].mean()))
            preds[f] = yv[tr].mean() + Xte @ b
        r2 = 1.0 - np.sum((yv-preds)**2)/np.sum((yv-yv.mean())**2)
        print(f"  {wname} {tname:4s}: 5f-CV R2={r2:+.3f} (r={np.corrcoef(yv,preds)[0,1]:+.3f}) | " +
              " ".join(f"{k}={v:+.2f}" for k, v in corrs.items()))
