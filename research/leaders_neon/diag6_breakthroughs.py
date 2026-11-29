"""Diagnostic 6: Deep test of the 4 breakthrough hypotheses (H-A Clear-Sky Solar Ratio, H-B Scarcity Convexity / Jensen,
H-C Intraday Wind/RL Ramps, H-D Provider Optimal Blend) across HIST (2023-24), R2 (2025-26), R3 (2026-27),
including EXACT INCREMENT scoring over live our_net (K=0.0195 and K=0.03) and correlation with EQF & Meow."""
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
R3 = R3.merge(raw[["day", "hour", "forecasts.thermal.announced_mw", "forecasts.thermal.available_mw"]], on=["day", "hour"])
R3 = R3.sort_values(["day", "hour"]).reset_index(drop=True)
R3["th_ann"] = R3["forecasts.thermal.announced_mw"] / 1000.0
R3["our_net_f"] = R3["our_net"].fillna(0.0)
R3["is_run"] = R3["day"] >= "2027-05-15"
R3["err_wind"] = R3["actual_wind"] - R3["da_view_wind"]
R3["err_solar"] = R3["actual_solar"] - R3["da_view_solar"]
R3["err_load"] = R3["actual_load"] - R3["da_view_load"]

piv = td.pivot(index="day", columns="team", values="pnl")
eqf = piv["Els Quantre Fantàstics"]; meow = piv["Meow"]; us = piv["bahnaci.cz"]

# Verify our_net reconstruction
chk = (R3["our_net_f"] * R3["spread"]).groupby(R3["day"]).sum()
print(f"our_net PnL max abs err vs published: {(chk - us).abs().max():.2e} EUR")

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
R2["err_wind"] = R2["forecasts.wind.realised_mw"] - R2["forecasts.wind.da_view_mw"]
R2["err_solar"] = R2["forecasts.solar.realised_mw"] - R2["forecasts.solar.da_view_mw"]
R2["err_load"] = R2["forecasts.load.realised_mw"] - R2["forecasts.load.da_view_mw"]
for v in ["wind", "solar", "load"]:
    arr = np.array([json.loads(s) if isinstance(s, str) else [np.nan]*4 for s in R2[f"forecasts.{v}.forecasters_mw"]], dtype=float)
    for p in range(1, 5):
        R2[f"{v}_p{p}"] = arr[:, p-1]
R2 = R2.drop_duplicates(["day", "hour"]).sort_values(["day", "hour"]).reset_index(drop=True)

# Add base features to all 3
def prep(df, is_hist=False):
    df = df.copy().sort_values(["day", "hour"]).reset_index(drop=True)
    df["w_gw"] = df["da_view_wind"] / 1000.0
    df["s_gw"] = df["da_view_solar"] / 1000.0
    df["l_gw"] = df["da_view_load"] / 1000.0
    df["rl_da"] = df["l_gw"] - df["w_gw"] - df["s_gw"]
    df["tg"] = df["rl_da"] - df["th_ann"]
    # Intraday ramps (within day D, strictly gate-legal!)
    for k in [1, 2, 3, 4, 6]:
        df[f"w_ramp{k}"] = df.groupby("day")["w_gw"].shift(-k) - df.groupby("day")["w_gw"].shift(k)
        # Forward-only and backward-only wind ramps!
        df[f"w_fwd{k}"] = df.groupby("day")["w_gw"].shift(-k) - df["w_gw"]
        df[f"w_bwd{k}"] = df["w_gw"] - df.groupby("day")["w_gw"].shift(k)
    df["w_ramp3_fill"] = df.groupby("day")["w_gw"].shift(-3).fillna(df.groupby("day")["w_gw"].transform("last")) - \
                         df.groupby("day")["w_gw"].shift(3).fillna(df.groupby("day")["w_gw"].transform("first"))
    # Also continuous ramp across midnight D-1 23:00 -> D (still 100% gate-legal!)
    df["w_bwd1_c"] = df["w_gw"] - df["w_gw"].shift(1)
    df["w_bwd3_c"] = df["w_gw"] - df["w_gw"].shift(3)
    df["w_fwd3_c"] = df.groupby("day")["w_gw"].shift(-3).fillna(df["w_gw"]) - df["w_gw"]
    df["w_slope_day"] = df.groupby("day")["w_gw"].transform(lambda x: np.polyfit(np.arange(len(x)), x, 1)[0])
    # Solar & Load & RL ramps
    df["s_ramp2"] = df.groupby("day")["s_gw"].shift(-2).fillna(0) - df.groupby("day")["s_gw"].shift(2).fillna(0)
    df["l_ramp3"] = df.groupby("day")["l_gw"].shift(-3).fillna(df["l_gw"]) - df.groupby("day")["l_gw"].shift(3).fillna(df["l_gw"])
    df["rl_ramp3"] = df.groupby("day")["rl_da"].shift(-3).fillna(df["rl_da"]) - df.groupby("day")["rl_da"].shift(3).fillna(df["rl_da"])
    # Clear-sky solar proxy (strictly causal trailing 21d 90th percentile of da_view_solar per hour, lagged 1d!)
    s_piv = df.pivot(index="day", columns="hour", values="s_gw")
    cs21 = s_piv.rolling(21, min_periods=7).quantile(0.90).shift(1)
    cs_mean21 = s_piv.rolling(21, min_periods=7).mean().shift(1)
    cs_map = cs21.stack().rename("s_csky")
    cm_map = cs_mean21.stack().rename("s_mean21")
    df = df.merge(cs_map.reset_index(), on=["day", "hour"], how="left")
    df = df.merge(cm_map.reset_index(), on=["day", "hour"], how="left")
    df["s_ratio"] = np.where(df["s_csky"] > 1.0, df["s_gw"] / df["s_csky"], np.nan)
    df["s_anom"] = np.where(df["s_csky"] > 1.0, df["s_gw"] - df["s_mean21"], 0.0)
    # Provider SD
    if is_hist:
        df["tot_sd"] = np.sqrt((df["wind_sd"]/1000)**2 + (df["solar_sd"]/1000)**2 + (df["load_sd"]/1000)**2)
    else:
        for v in ["wind", "solar", "load"]:
            df[f"{v}_sd"] = df[[f"{v}_p{i}" for i in range(1,5)]].std(axis=1) / 1000.0
        df["tot_sd"] = np.sqrt(df["wind_sd"]**2 + df["solar_sd"]**2 + df["load_sd"]**2)
    return df

HIST = prep(HIST, is_hist=True)
R2 = prep(R2, is_hist=False)
R3 = prep(R3, is_hist=False)

# === H-A: CLEAR-SKY SOLAR RATIO (CLOUDY vs SUNNY MIDDAY) ===
print("\n=== H-A: SOLAR ANOMALY / CLEAR-SKY RATIO (s_gw / s_csky) ACROSS ALL ERAS ===")
rbins = [0.0, 0.5, 0.7, 0.85, 0.95, 1.5]
for metric in ["err_solar", "spread"]:
    out = {}
    for name, df in [("HIST", HIST), ("R2", R2), ("R3_pre", R3[~R3["is_run"]]), ("R3_run", R3[R3["is_run"]])]:
        sub = df[df["s_ratio"].notna() & (df["s_csky"] > 3.0)]
        b = pd.cut(sub["s_ratio"], rbins)
        g = sub.groupby(b, observed=False)[metric].agg(["count", "mean"])
        fmt = "{:+6.0f}({:4d})" if metric == "err_solar" else "{:+5.1f}({:4d})"
        out[name] = g.apply(lambda r: fmt.format(r["mean"], int(r["count"])) if r["count"] >= 10 else "  -       ", axis=1)
    print(f"-- {metric} by solar_ratio (when clear_sky > 3 GW) --")
    print(pd.DataFrame(out).to_string())

# Check corr of -s_anom strategy with EQF & Meow!
q_sa = np.clip(-15.0 * R3["s_anom"].fillna(0.0), -180, 180)
p_sa = (q_sa * R3["spread"]).groupby(R3["day"]).sum()
for wname, m in [("all", R3["day"]>="2026-11-23"), ("pre", ~R3["is_run"]), ("run", R3["is_run"])]:
    days = sorted(R3.loc[m, "day"].unique())
    s = p_sa.loc[days]
    print(f"  -s_anom (long cloudy / short sunny) {wname:3s}: mean={s.mean()/1e3:+5.2f}k t={s.mean()/s.std()*np.sqrt(len(s)):+5.2f} | "
          f"corr EQF={s.corr(eqf.loc[days]):+.3f} Meow={s.corr(meow.loc[days]):+.3f} us={s.corr(us.loc[days]):+.3f}")

# === H-C: INTRADAY WIND RAMP MECHANISM CHECK ===
print("\n=== H-C: INTRADAY WIND RAMP MECHANISM (CORR WITH err_wind AND spread, PLUS DAY-CLUSTERED t) ===")
for feat in ["w_ramp1", "w_ramp2", "w_ramp3", "w_ramp3_fill", "w_ramp4", "w_ramp6", "w_fwd3", "w_bwd3", "w_bwd3_c", "w_fwd3_c", "w_slope_day", "rl_ramp3", "l_ramp3"]:
    parts = []
    for name, df in [("HIST", HIST), ("R2", R2), ("R3_pre", R3[~R3["is_run"]]), ("R3_run", R3[R3["is_run"]])]:
        x = df[feat]; ok = x.notna() & df["spread"].notna()
        z = (x[ok] - x[ok].mean()) / x[ok].std()
        ds = pd.Series(z.values * df.loc[ok, "spread"].values).groupby(df.loc[ok, "day"].values).sum()
        t = ds.mean() / (ds.std() / np.sqrt(len(ds)))
        cw = np.corrcoef(x[ok], df.loc[ok, "err_wind"])[0, 1]
        parts.append(f"{name}:t={t:+5.2f}(ew={cw:+.2f})")
    print(f"  {feat:12s}: " + " | ".join(parts))

# === H-B & H-C & COMBINED: EXACT INCREMENT EVALUATION OVER LIVE our_net (R3) + STANDALONE ON HIST & R2 ===
print("\n=== EXACT INCREMENT EVALUATION OVER LIVE our_net (300d R3, K=0.0195 and K=0.03) + HIST & R2 ===")

def eval_increment(dq_r3, dq_r2, dq_hist, name):
    # R3 increment over our_net_f: dPnL = (q_new - q_old)*spread - K*(q_new^2 - q_old^2)
    # Wait: published PnL already has our own impact K*q_old^2 baked into DA, so adding dq = q_new - q_old:
    # Linear proxy formula from SYNTHESIS/opp180_els:
    # dPnL_h = dq * spread - K * dq * q_old - K * dq^2  (wait: let's check both K*(q_new^2 - q_old^2) and dq*(spread - K*(q_old + dq))!)
    # Notice: K*(q_new^2 - q_old^2) = K*(2*q_old*dq + dq^2), whereas runaway_hour_prof & runaway_solar_load used:
    #   delta = dq*s - K*dq*(q + dq) = dq*s - K*q*dq - K*dq^2!
    # Wait: why K*dq*(q+dq) vs K*(q_new^2 - q_old^2)?
    # Because observed DA already includes +K*q_old, so observed spread = spread_0 - K*q_old.
    # New spread = spread_0 - K*(q_old + dq) = spread - K*dq.
    # New PnL - Old PnL = (q_old + dq)*(spread - K*dq) - q_old*spread = dq*spread - K*q_old*dq - K*dq^2!
    # EXACTLY `dq * spread - K * dq * (q_old + dq)`! That's exact algebra!
    q0 = R3["our_net_f"].to_numpy(float)
    q1 = np.clip(q0 + dq_r3, -180.0, 180.0)
    dq = q1 - q0
    sp = R3["spread"].to_numpy(float)
    days = R3["day"].values

    def stats(dp_h, day_arr):
        d = pd.Series(dp_h).groupby(day_arr).sum()
        mean = d.mean()
        t = mean / (d.std() / np.sqrt(len(d))) if d.std() > 1e-9 else 0.0
        n = len(d)
        h1 = d.iloc[:n//2].mean()
        h2 = d.iloc[n//2:].mean()
        last60 = d.iloc[-60:]
        l60_m = last60.mean(); l60_t = l60_m / (last60.std() / np.sqrt(len(last60))) if last60.std() > 1e-9 else 0.0
        run = d.loc[d.index >= "2027-05-15"].mean()
        ex5 = d.sort_values().iloc[:-5].mean()
        worst = d.min()
        return dict(mean=mean, t=t, h1=h1, h2=h2, l60=l60_m, l60_t=l60_t, run=run, ex5=ex5, worst=worst, ser=d)

    s195 = stats(dq * sp - 0.0195 * dq * (q0 + dq), days)
    s030 = stats(dq * sp - 0.0300 * dq * (q0 + dq), days)

    # Pre-180 history standalone (at cap 180, K=0.0195, own impact -K*dq^2)
    q_r2 = np.clip(dq_r2, -180.0, 180.0)
    d_r2 = pd.Series(q_r2 * R2["spread"].to_numpy(float) - 0.0195 * q_r2**2).groupby(R2["day"].values).sum()
    t_r2 = d_r2.mean() / (d_r2.std() / np.sqrt(len(d_r2))) if d_r2.std() > 1e-9 else 0.0

    q_h = np.clip(dq_hist, -180.0, 180.0)
    d_h = pd.Series(q_h * HIST["spread"].to_numpy(float) - 0.0195 * q_h**2).groupby(HIST["day"].values).sum()
    t_h = d_h.mean() / (d_h.std() / np.sqrt(len(d_h))) if d_h.std() > 1e-9 else 0.0

    c_eqf = s195["ser"].corr(eqf.loc[s195["ser"].index])
    c_mw = s195["ser"].corr(meow.loc[s195["ser"].index])
    print(f"{name:28s} | K.0195: {s195['mean']:+6.0f}(t={s195['t']:+5.2f}) | K.03: {s030['mean']:+6.0f}(t={s030['t']:+5.2f}) | "
          f"H1/H2: {s195['h1']:+5.0f}/{s195['h2']:+5.0f} | L60: {s195['l60']:+5.0f}(t={s195['l60_t']:+4.2f}) | "
          f"run:{s195['run']:+5.0f} | ex5:{s195['ex5']:+5.0f} | min:{s195['worst']/1e3:+5.1f}k | "
          f"R2:{d_r2.mean():+5.0f}(t={t_r2:+4.2f}) | HIST:{d_h.mean():+5.0f}(t={t_h:+4.2f}) | cE={c_eqf:+.2f} cM={c_mw:+.2f}")

# Test candidates!
# 1. Thermal scarcity convexity: tg_tight = max(0, rl_da - th_ann + 16)
for c_thr, gain in [(-16.0, 15.0), (-16.0, 30.0), (-15.0, 25.0), (-15.0, 40.0)]:
    dq3 = np.clip(gain * np.maximum(0.0, R3["tg"].to_numpy() - c_thr), 0, 80)
    dq2 = np.clip(gain * np.maximum(0.0, R2["tg"].to_numpy() - c_thr), 0, 80)
    dqh = np.clip(gain * np.maximum(0.0, HIST["tg"].to_numpy() - c_thr), 0, 80)
    eval_increment(dq3, dq2, dqh, f"TG_tight(>{c_thr:+.0f},g={gain:.0f})")

# 2. Jensen scarcity x variance: max(0, tg + 16) * tot_sd^2
for gain in [10.0, 20.0]:
    dq3 = np.clip(gain * np.maximum(0.0, R3["tg"].to_numpy() + 16.0) * (R3["tot_sd"].to_numpy()**2), 0, 80)
    dq2 = np.clip(gain * np.maximum(0.0, R2["tg"].to_numpy() + 16.0) * (R2["tot_sd"].to_numpy()**2), 0, 80)
    dqh = np.clip(gain * np.maximum(0.0, HIST["tg"].to_numpy() + 16.0) * (HIST["tot_sd"].to_numpy()**2), 0, 80)
    eval_increment(dq3, dq2, dqh, f"Jensen_TG_var(g={gain:.0f})")

# 3. Intraday wind ramp (w_ramp3_fill, w_bwd3_c, w_fwd3_c)
for col, gain in [("w_ramp3_fill", 10.0), ("w_ramp3_fill", 20.0), ("w_bwd3_c", 15.0), ("w_fwd3_c", 15.0), ("w_slope_day", 120.0)]:
    dq3 = np.clip(gain * R3[col].fillna(0.0).to_numpy(), -60, 60)
    dq2 = np.clip(gain * R2[col].fillna(0.0).to_numpy(), -60, 60)
    dqh = np.clip(gain * HIST[col].fillna(0.0).to_numpy(), -60, 60)
    eval_increment(dq3, dq2, dqh, f"WRamp({col},g={gain:.0f})")

# 4. Clear-sky solar anomaly (-s_anom)
for gain in [8.0, 15.0]:
    dq3 = np.clip(-gain * R3["s_anom"].fillna(0.0).to_numpy(), -60, 60)
    dq2 = np.clip(-gain * R2["s_anom"].fillna(0.0).to_numpy(), -60, 60)
    dqh = np.clip(-gain * HIST["s_anom"].fillna(0.0).to_numpy(), -60, 60)
    eval_increment(dq3, dq2, dqh, f"SolarAnom(-s_anom,g={gain:.0f})")

# 5. Combined structural: TG_tight + WRamp
dq3 = np.clip(25.0 * np.maximum(0.0, R3["tg"].to_numpy() + 16.0), 0, 80) + np.clip(15.0 * R3["w_ramp3_fill"].fillna(0.0).to_numpy(), -60, 60)
dq2 = np.clip(25.0 * np.maximum(0.0, R2["tg"].to_numpy() + 16.0), 0, 80) + np.clip(15.0 * R2["w_ramp3_fill"].fillna(0.0).to_numpy(), -60, 60)
dqh = np.clip(25.0 * np.maximum(0.0, HIST["tg"].to_numpy() + 16.0), 0, 80) + np.clip(15.0 * HIST["w_ramp3_fill"].fillna(0.0).to_numpy(), -60, 60)
eval_increment(dq3, dq2, dqh, "COMBO(TG_tight+WRamp)")
