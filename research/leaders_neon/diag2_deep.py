"""Diagnostic 2: Deep dive into DGP (wind/solar/load/thermal errors across 2023-2027), merit-order nonlinearity,
DA-vs-R_hat mechanics, hour-by-hour seasonality, and EQF/Meow factor decomposition."""
import numpy as np
import pandas as pd
from pathlib import Path

ROOT = Path("/home/dev/projects/personal/second-foundation-quant")
DATA = ROOT / "data" / "lead180_runaway"

td = pd.read_parquet(DATA / "teams_day.parquet")
hr = pd.read_parquet(DATA / "hours.parquet")
fc = pd.read_parquet(DATA / "forecasts.parquet")
raw = pd.read_parquet(DATA / "r3_analysis_raw.parquet")

hr["day"] = hr["day"].astype(str)
td["day"] = td["day"].astype(str)
fc["day"] = fc["day"].astype(str)

f_piv = fc.pivot_table(index=["day", "hour"], columns=["variable", "provider"], values="forecast")
f_piv.columns = [f"{v}_p{p}" for v, p in f_piv.columns]
dv = fc.groupby(["day", "hour", "variable"])[["da_view", "actual"]].first().unstack("variable")
dv.columns = [f"{c}_{v}" for c, v in dv.columns]
H = hr.merge(f_piv.reset_index(), on=["day", "hour"]).merge(dv.reset_index(), on=["day", "hour"])
H["ym"] = H["day"].str[:7]
H["month"] = pd.to_datetime(H["day"]).dt.month
H["rl_da"] = (H["da_view_load"] - H["da_view_wind"] - H["da_view_solar"]) / 1000.0
H["rl_act"] = (H["actual_load"] - H["actual_wind"] - H["actual_solar"]) / 1000.0
H["rl_err"] = H["rl_act"] - H["rl_da"]
H["err_wind"] = H["actual_wind"] - H["da_view_wind"]
H["err_solar"] = H["actual_solar"] - H["da_view_solar"]
H["err_load"] = H["actual_load"] - H["da_view_load"]
H["is_run"] = H["day"] >= "2027-05-15"

# 1. Nonlinear merit order: realised vs rl_act and DA vs rl_da, AND spread vs rl_da quantiles!
print("=== 1. MERIT ORDER CURVE: REALISED & DA & SPREAD BY RL_DA DECILE (pre vs run) ===")
for wname, m in [("pre", ~H["is_run"]), ("run", H["is_run"])]:
    sub = H[m].copy()
    sub["q"] = pd.qcut(sub["rl_da"], 10)
    g = sub.groupby("q", observed=False).agg(
        rl_da=("rl_da", "mean"),
        da=("da", "mean"),
        real=("realised", "mean"),
        sp=("spread", "mean"),
        sp_med=("spread", "median"),
        sp_sd=("spread", "std"),
        sp_skew=("spread", "skew"),
        c_res=("c_residual", "mean"),
        c_sol=("c_solar", "mean"),
        c_wnd=("c_wind", "mean"),
        sol_gw=("da_view_solar", lambda x: x.mean()/1000),
        wnd_gw=("da_view_wind", lambda x: x.mean()/1000),
    )
    print(f"-- {wname} --")
    print(g.round(2).to_string())

# 2. Check ACTUAL merit-order slope d(realised)/d(rl_act) vs rl_act bins!
print("\n=== 2. TRUE MERIT-ORDER SLOPE d(realised)/d(rl_act) BY RL_ACT BIN (EUR/MWh per GW) ===")
H["rl_bin"] = pd.cut(H["rl_act"], [-50, 0, 10, 20, 30, 40, 50, 100])
for b, g in H.groupby("rl_bin", observed=False):
    if len(g) < 30: continue
    sl = np.cov(g["realised"], g["rl_act"])[0, 1] / np.var(g["rl_act"])
    sl_da = np.cov(g["da"], g["rl_da"])[0, 1] / np.var(g["rl_da"])
    print(f"  RL {str(b):12s} (n={len(g):4d}): mean_R={g['realised'].mean():6.1f}, mean_DA={g['da'].mean():6.1f}, "
          f"dR/dRL={sl:5.2f}, dDA/dRL={sl_da:5.2f}, mean_sp={g['spread'].mean():+6.2f}, c_res={g['c_residual'].mean():+6.2f}")

# 3. Check if actual_wind/solar/load errors depend on MONTH or LEVEL across HIST (2023-24) + R2 + R3!
print("\n=== 3. HISTORICAL CHECK (2023-24 hist_hourly.parquet) ===")
hist = pd.read_parquet(ROOT / "data" / "lead180_fund" / "hist_hourly.parquet")
print("hist shape:", hist.shape, "cols:", list(hist.columns)[:25])
# Find date/month and wind/solar/load/da/realised cols
tcol = [c for c in hist.columns if "utc" in c or "time" in c or "date" in c or c == "day"][0]
hist["dt"] = pd.to_datetime(hist[tcol], utc=True)
hist["year"] = hist["dt"].dt.year
hist["month"] = hist["dt"].dt.month
hist["hour"] = hist["dt"].dt.hour
if "spread" not in hist.columns and {"realised", "da"} <= set(hist.columns):
    hist["spread"] = hist["realised"] - hist["da"]
# Print monthly mean spread by hour block in 2023 & 2024
sp_col = "spread"
hist["block"] = pd.cut(hist["hour"], [-1,5,9,13,19,23], labels=["night","morn","solar","eve","late"])
print("-- Hist monthly mean spread by block (2023-2024 combined) --")
print(hist.pivot_table(index="month", columns="block", values=sp_col, aggfunc="mean", observed=False).round(1).to_string())
# Also check hist RL_da deciles!
if {"load_view", "wind_view", "solar_view"} <= set(hist.columns):
    hist["rl_da"] = (hist["load_view"] - hist["wind_view"] - hist["solar_view"]) / 1000.0
    hist["q"] = pd.qcut(hist["rl_da"], 10)
    print("-- Hist spread by rl_da decile (2023-2024) --")
    print(hist.groupby("q", observed=False).agg(rl=("rl_da","mean"), sp=("spread","mean"), sp_med=("spread","median"), sp_sd=("spread","std"), skew=("spread","skew")).round(2).to_string())

# 4. Check solar/wind error by hour of day (is there a phase shift / UTC-vs-CET / DST bug in forecasts?)
print("\n=== 4. R3 MEAN FORECAST ERRORS (actual - da_view, MW) BY UTC HOUR (pre vs run) ===")
for wname, m in [("pre", ~H["is_run"]), ("run", H["is_run"])]:
    sub = H[m]
    g = sub.groupby("hour").agg(
        sp=("spread", "mean"),
        da=("da", "mean"),
        ew=("err_wind", "mean"),
        es=("err_solar", "mean"),
        el=("err_load", "mean"),
        cs=("c_solar", "mean"),
        cw=("c_wind", "mean"),
        cr=("c_residual", "mean"),
        sol_da=("da_view_solar", "mean"),
    )
    print(f"-- {wname} --")
    print(g.round(1).to_string())

# 5. Check PCA of ALL 21 teams' daily PnL in pre vs run!
print("\n=== 5. PCA / SVD OF 21 TEAMS DAILY PNL (RUNAWAY >= 2027-05-15) ===")
piv = td.pivot(index="day", columns="team", values="pnl").fillna(0.0)
P_run = piv.loc[piv.index >= "2027-05-15"]
# Drop zero-variance teams
P_run = P_run.loc[:, P_run.std() > 100]
Pz = (P_run - P_run.mean()) / P_run.std()
U, S, Vt = np.linalg.svd(Pz.to_numpy(), full_matrices=False)
var_exp = (S**2) / np.sum(S**2)
print("Top 6 PC variance explained:", np.round(var_exp[:6], 3))
loadings = pd.DataFrame(Vt[:4].T, index=P_run.columns, columns=["PC1", "PC2", "PC3", "PC4"])
loadings["mean_k"] = P_run.mean() / 1000.0
loadings["jun_aug_k"] = piv.loc[(piv.index >= "2027-06-01") & (piv.index < "2027-09-01"), P_run.columns].mean() / 1000.0
loadings["sep_k"] = piv.loc[piv.index >= "2027-09-01", P_run.columns].mean() / 1000.0
print(loadings.sort_values("mean_k", ascending=False).round(3).to_string())

# Correlate top 4 PCs with day-level market variables!
D = H.groupby("day").agg(
    sp_sum=("spread", "sum"),
    sp_abs=("spread", lambda x: np.abs(x).sum()),
    sp_solar=("spread", lambda x: x.iloc[10:15].sum()),
    sp_night=("spread", lambda x: x.iloc[0:6].sum()),
    sp_eve=("spread", lambda x: x.iloc[15:21].sum()),
    cw=("c_wind", "sum"), cs=("c_solar", "sum"), cl=("c_load", "sum"), ct=("c_thermal", "sum"), cr=("c_residual", "sum"),
    da_mean=("da", "mean"), da_std=("da", "std"),
).loc[P_run.index]
# Sign-align PCs so EQF has positive loading on PC1
for k in range(4):
    pc = pd.Series(U[:, k], index=P_run.index)
    corrs = D.apply(lambda c: c.corr(pc))
    print(f"PC{k+1} corrs: " + " ".join(f"{col}={v:+.2f}" for col, v in corrs.items()))
