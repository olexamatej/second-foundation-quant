"""Diagnostic 8: Final verification & adversarial audit:
1. Per-provider check on load anomaly (l_anom_wd) and wind anomaly (w_anom) — complete DGP map!
2. Parameter plateau & sensitivity check for TG_tight, WRamp3, SolAnom, LoadAnomWD.
3. CRITICAL LIVE-REGIME CHECK: Increment specifically on 2027-07-01..2027-09-18 (80d when rhatu0.55/0.60 was LIVE!)
   vs 2027-04-05..2027-06-30 (jump+shape v2rs) vs 2026-11-23..2027-04-04 (early r3).
4. Exact R2 diagnostic (why R2i was -36 for TG_tight: check corr(tg_tight, our_net_r2) vs our_net_r3!).
5. Check whether solar_p1 - da_view_solar (or residual solar_anom after p1) adds anything over s_anom.
6. Final clean increment summary table for our best candidate(s), plus EQF/Meow residual check.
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
R3 = R3.merge(raw[["day", "hour", "forecasts.thermal.announced_mw", "forecasts.thermal.available_mw"]], on=["day", "hour"])
R3 = R3.sort_values(["day", "hour"]).reset_index(drop=True)
R3["th_ann"] = R3["forecasts.thermal.announced_mw"] / 1000.0
R3["our_net_f"] = R3["our_net"].fillna(0.0)
R3["is_run"] = R3["day"] >= "2027-05-15"

piv = td.pivot(index="day", columns="team", values="pnl")
eqf = piv["Els Quantre Fantàstics"]; meow = piv["Meow"]; us = piv["bahnaci.cz"]

# --- Load HIST ---
HIST = pd.read_parquet(ROOT / "data" / "lead180_fund" / "hist_hourly.parquet")
HIST["dt"] = pd.to_datetime(HIST["t"], utc=True)
HIST["day"] = HIST["dt"].dt.strftime("%Y-%m-%d")
HIST["th_ann"] = HIST["thermal_ann"] / 1000.0
HIST["da_view_wind"] = HIST["wind_view"]
HIST["da_view_solar"] = HIST["solar_view"]
HIST["da_view_load"] = HIST["load_view"]
HIST = HIST.sort_values(["day", "hour"]).reset_index(drop=True)

# --- Load R2 ---
r2_files = sorted(glob.glob(str(ROOT / "data" / "live180_incr" / "r2_*.csv")))
R2 = pd.concat([pd.read_csv(f) for f in r2_files], ignore_index=True)
R2["dt"] = pd.to_datetime(R2["delivery_utc"], utc=True)
R2["day"] = R2["dt"].dt.strftime("%Y-%m-%d")
R2["hour"] = R2["dt"].dt.hour
R2["spread"] = R2["market.spread_eur_mwh"]
R2["da_view_wind"] = R2["forecasts.wind.da_view_mw"]
R2["da_view_solar"] = R2["forecasts.solar.da_view_mw"]
R2["da_view_load"] = R2["forecasts.load.da_view_mw"]
R2["actual_load"] = R2["forecasts.load.realised_mw"]
R2["actual_wind"] = R2["forecasts.wind.realised_mw"]
R2["actual_solar"] = R2["forecasts.solar.realised_mw"]
R2["th_ann"] = R2["forecasts.thermal.announced_mw"] / 1000.0
R2["our_net_f"] = R2["team.net_energy_mwh"].fillna(0.0)
for v in ["wind", "solar", "load"]:
    arr = np.array([json.loads(s) if isinstance(s, str) else [np.nan]*4 for s in R2[f"forecasts.{v}.forecasters_mw"]], dtype=float)
    for p in range(1, 5):
        R2[f"{v}_p{p}"] = arr[:, p-1]
R2 = R2.drop_duplicates(["day", "hour"]).sort_values(["day", "hour"]).reset_index(drop=True)

def prep(df):
    df = df.copy().sort_values(["day", "hour"]).reset_index(drop=True)
    dt = pd.to_datetime(df["day"])
    df["dow"] = dt.dt.day_of_week
    df["is_wknd"] = (df["dow"] >= 5).astype(int)
    df["w_gw"] = df["da_view_wind"] / 1000.0
    df["s_gw"] = df["da_view_solar"] / 1000.0
    df["l_gw"] = df["da_view_load"] / 1000.0
    df["rl_da"] = df["l_gw"] - df["w_gw"] - df["s_gw"]
    df["tg"] = df["rl_da"] - df["th_ann"]
    for k in [2, 3, 4]:
        df[f"w_ramp{k}"] = df.groupby("day")["w_gw"].shift(-k).fillna(df.groupby("day")["w_gw"].transform("last")) - \
                           df.groupby("day")["w_gw"].shift(k).fillna(df.groupby("day")["w_gw"].transform("first"))
    # Solar causal anomaly
    piv_s = df.pivot(index="day", columns="hour", values="s_gw")
    m21 = piv_s.rolling(21, min_periods=7).mean().shift(1)
    q90 = piv_s.rolling(21, min_periods=7).quantile(0.90).shift(1)
    df = df.merge(m21.stack().rename("s_m21").reset_index(), on=["day", "hour"], how="left")
    df = df.merge(q90.stack().rename("s_q90").reset_index(), on=["day", "hour"], how="left")
    df["s_anom"] = np.where(df["s_q90"] > 1.0, df["s_gw"] - df["s_m21"], 0.0)
    # Weekday-aware load anomaly
    df["l_anom_wd"] = np.nan
    for wk in [0, 1]:
        sub = df[df["is_wknd"] == wk]
        piv_l = sub.pivot(index="day", columns="hour", values="l_gw")
        m_l = piv_l.rolling(14, min_periods=3).mean().shift(1).stack().rename("lm")
        m_df = sub[["day", "hour"]].merge(m_l.reset_index(), on=["day", "hour"], how="left")
        df.loc[df["is_wknd"] == wk, "l_anom_wd"] = df.loc[df["is_wknd"] == wk, "l_gw"].values - m_df["lm"].values
    return df

HIST = prep(HIST); R2 = prep(R2); R3 = prep(R3)

# === 1. PER-PROVIDER LOAD ANOMALY MECHANISM ===
print("=== 1. PER-PROVIDER CORR: (actual_load - load_p) vs l_anom_wd ===")
for name, df in [("R2", R2), ("R3_pre", R3[~R3["is_run"]]), ("R3_run", R3[R3["is_run"]])]:
    sub = df[df["l_anom_wd"].notna()]
    cs = [f"p{p}={np.corrcoef(sub['l_anom_wd'], sub['actual_load'] - sub[f'load_p{p}'])[0,1]:+.3f}" for p in range(1,5)]
    print(f"  {name:6s}: " + "  ".join(cs))

# Also check R2 corr(tg_tight, our_net_f) vs R3!
print("\n=== 2. WHY R2 INCREMENT OF TG_TIGHT WAS FLAT WHILE STANDALONE R2/HIST/R3 WERE POSITIVE ===")
for name, df in [("R2", R2), ("R3_all", R3), ("R3_rhatu(Jul-Sep)", R3[R3["day"] >= "2027-07-01"])]:
    tg_t = np.maximum(0.0, df["tg"] + 15.0)
    m_pos = tg_t > 0
    print(f"  {name:18s}: corr(tg_tight, our_net)={tg_t.corr(df['our_net_f']):+.3f} | "
          f"mean our_net when tg>-15: {df.loc[m_pos, 'our_net_f'].mean():+5.1f} MW (frac hrs={m_pos.mean():.3f}) | "
          f"mean spread when tg>-15: {df.loc[m_pos, 'spread'].mean():+5.2f} EUR")

# === 3. PARAMETER PLATEAU & SUB-ERA BREAKDOWN (INCLUDING LIVE RHATU 2027-07-01..09-18!) ===
print("\n=== 3. PARAMETER PLATEAU & SUB-ERA BREAKDOWN (R3 INCREMENT OVER LIVE our_net, K=0.0195 & K=0.03) ===")
def score_detail(fn, name):
    q0 = R3["our_net_f"].to_numpy(float)
    dq_raw = fn(R3)
    q1 = np.clip(q0 + dq_raw, -180.0, 180.0)
    dq = q1 - q0
    sp = R3["spread"].to_numpy(float)
    days = R3["day"].values
    d195 = pd.Series(dq * sp - 0.0195 * dq * (q0 + dq)).groupby(days).sum()
    d030 = pd.Series(dq * sp - 0.0300 * dq * (q0 + dq)).groupby(days).sum()
    t195 = d195.mean() / (d195.std() / np.sqrt(len(d195)))
    t030 = d030.mean() / (d030.std() / np.sqrt(len(d030)))
    # Sub-eras of R3 by our live strategy!
    e1 = d195.loc[d195.index < "2027-04-05"]                                 # early v2rs (133d)
    e2 = d195.loc[(d195.index >= "2027-04-05") & (d195.index < "2027-07-01")] # jump+shape (87d)
    e3 = d195.loc[d195.index >= "2027-07-01"]                                # rhatu0.55/0.60 LIVE (80d)!
    t_e3 = e3.mean() / (e3.std() / np.sqrt(len(e3)))
    l60 = d195.iloc[-60:]
    t_l60 = l60.mean() / (l60.std() / np.sqrt(len(l60)))
    ex5 = d195.sort_values().iloc[:-5].mean()
    worst = d195.min()
    # R2 standalone (180 MW cap, K=0.0195) AND R2 increment (60 MW cap)
    dq2 = np.clip(fn(R2), -180.0, 180.0)
    d2_s = pd.Series(dq2 * R2["spread"].to_numpy(float) - 0.0195 * dq2**2).groupby(R2["day"].values).sum()
    t2_s = d2_s.mean() / (d2_s.std() / np.sqrt(len(d2_s)))
    q0_2 = R2["our_net_f"].to_numpy(float)
    dq2_i = np.clip(q0_2 + fn(R2)/3.0, -60.0, 60.0) - q0_2
    d2_i = pd.Series(dq2_i * R2["spread"].to_numpy(float) - 0.0195 * dq2_i * (q0_2 + dq2_i)).groupby(R2["day"].values).sum()
    t2_i = d2_i.mean() / (d2_i.std() / np.sqrt(len(d2_i)))
    # HIST standalone
    dqh = np.clip(fn(HIST), -180.0, 180.0)
    dh = pd.Series(dqh * HIST["spread"].to_numpy(float) - 0.0195 * dqh**2).groupby(HIST["day"].values).sum()
    th = dh.mean() / (dh.std() / np.sqrt(len(dh)))
    # Mean |dq| in MW
    mean_dq = np.mean(np.abs(dq))
    print(f"{name:26s} | |dq|={mean_dq:4.1f} | R3:{d195.mean():+5.0f}({t195:+4.2f}) K3:{d030.mean():+5.0f}({t030:+4.2f}) | "
          f"E1/E2/RHAT:{e1.mean():+5.0f}/{e2.mean():+5.0f}/{e3.mean():+5.0f}({t_e3:+4.2f}) | "
          f"L60:{l60.mean():+5.0f}({t_l60:+4.2f}) | ex5:{ex5:+5.0f} | min:{worst/1e3:+5.1f}k | "
          f"R2s:{d2_s.mean():+4.0f}({t2_s:+4.2f}) R2i:{d2_i.mean():+4.0f}({t2_i:+4.2f}) H:{dh.mean():+5.0f}({th:+4.2f})")
    return d195

print("-- A. TG_tight plateau --")
for thr, g in [(-17, 20), (-16, 25), (-15.5, 25), (-15, 30), (-15, 35), (-14, 40)]:
    score_detail(lambda df, thr=thr, g=g: np.clip(g * np.maximum(0.0, df["tg"].to_numpy() - thr), 0.0, 80.0), f"TG(>{thr},g{g})")

print("-- B. WRamp plateau --")
for k, g in [(2, 12), (3, 8), (3, 12), (3, 16), (4, 10)]:
    score_detail(lambda df, k=k, g=g: np.clip(g * df[f"w_ramp{k}"].fillna(0.0).to_numpy(), -50.0, 50.0), f"WRamp{k}(g{g})")

print("-- C. SolarAnom & LoadAnom plateau --")
for g in [5, 8, 12]:
    score_detail(lambda df, g=g: np.clip(-g * df["s_anom"].fillna(0.0).to_numpy(), -50.0, 50.0), f"SolAnom(g{g})")
for g in [10, 15, 20]:
    score_detail(lambda df, g=g: np.clip(g * df["l_anom_wd"].fillna(0.0).to_numpy(), -50.0, 50.0), f"LoadAnomWD(g{g})")

print("-- D. Combined candidates --")
fn_tg = lambda df: np.clip(25.0 * np.maximum(0.0, df["tg"].to_numpy() + 15.5), 0.0, 70.0)
fn_wr = lambda df: np.clip(12.0 * df["w_ramp3"].fillna(0.0).to_numpy(), -50.0, 50.0)
fn_sa = lambda df: np.clip(-8.0 * df["s_anom"].fillna(0.0).to_numpy(), -50.0, 50.0)
fn_la = lambda df: np.clip(12.0 * df["l_anom_wd"].fillna(0.0).to_numpy(), -50.0, 50.0)

d_tw = score_detail(lambda df: fn_tg(df) + fn_wr(df), "CAND1: TG+WRamp3")
d_tws = score_detail(lambda df: fn_tg(df) + fn_wr(df) + fn_sa(df), "CAND2: TG+WR+SolAnom")
d_twsl = score_detail(lambda df: fn_tg(df) + fn_wr(df) + fn_sa(df) + fn_la(df), "CAND3: TG+WR+SA+LoadAnom")
d_twl = score_detail(lambda df: fn_tg(df) + fn_wr(df) + fn_la(df), "CAND4: TG+WR+LoadAnom")

# === 4. DAY-LEVEL CORRELATION MATRIX OF THE 4 NEW ORTHOGONAL SIGNALS ===
print("\n=== 4. CORRELATION MATRIX OF THE 4 NEW SIGNALS (R3 DAILY INCREMENTS, K=0.0195) ===")
def get_inc(fn):
    q0 = R3["our_net_f"].to_numpy(float)
    dq = np.clip(q0 + fn(R3), -180.0, 180.0) - q0
    return pd.Series(dq * R3["spread"].to_numpy(float) - 0.0195 * dq * (q0 + dq)).groupby(R3["day"].values).sum()

M = pd.DataFrame({
    "TG_tight": get_inc(fn_tg),
    "WRamp3": get_inc(fn_wr),
    "SolAnom": get_inc(fn_sa),
    "LoadAnom": get_inc(fn_la),
    "our_pnl": us,
    "EQF": eqf,
    "Meow": meow,
})
print(M.corr().round(3).to_string())

# === 5. BOOTSTRAP / PLACEBO CHECK ON CAND1 & CAND2 ===
print("\n=== 5. SIGN-FLIP / PERMUTATION CHECK ON R3 INCREMENTS ===")
rng = np.random.default_rng(42)
for name, s in [("TG_tight", get_inc(fn_tg)), ("WRamp3", get_inc(fn_wr)), ("CAND1(TG+WR)", d_tw), ("CAND2(TG+WR+SA)", d_tws), ("CAND3(4-leg)", d_twsl)]:
    obs = s.mean()
    # Bootstrap 95% CI of mean EUR/d
    boots = [s.sample(len(s), replace=True, random_state=int(rng.integers(1e9))).mean() for _ in range(2000)]
    p_pos = np.mean(np.array(boots) > 0)
    ci_lo, ci_hi = np.percentile(boots, [5, 95])
    # Monthly win rate
    ym_m = s.groupby(s.index.str[:7]).mean()
    m_pos = int((ym_m > 0).sum())
    print(f"  {name:16s}: mean={obs:+6.0f}/d, 90% CI=[{ci_lo:+5.0f}, {ci_hi:+5.0f}], P(mean>0)={p_pos:.3f}, months+={m_pos}/{len(ym_m)}")
