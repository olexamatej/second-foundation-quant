"""Fast diagnostic 1: Anatomy of EQF & Meow runaway, limit-order/MM test, supply curve, midnight jumps, provider biases."""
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
raw["day"] = pd.to_datetime(raw["delivery_utc"], utc=True).dt.strftime("%Y-%m-%d")
raw["hour"] = raw["hour_utc"].astype(int)

# 1. Strategy timeline of our live book
print("=== 1. OUR LIVE STRATEGY TIMELINE IN R3 ===")
st = raw.groupby("day")["strategy"].first()
runs = []
prev = None
for d, s in st.items():
    if s != prev:
        runs.append([d, d, s, 1])
        prev = s
    else:
        runs[-1][1] = d
        runs[-1][3] += 1
for r in runs:
    print(f"  {r[0]} .. {r[1]} ({r[3]:3d}d): {r[2]}")

# Pivot teams
piv = td.pivot(index="day", columns="team", values="pnl")
eqf = piv["Els Quantre Fantàstics"]
meow = piv["Meow"]
us = piv["bahnaci.cz"]
field = piv.drop(columns=["Els Quantre Fantàstics", "Meow", "bahnaci.cz"]).mean(axis=1)

# Build wide hourly table with all forecasts
f_piv = fc.pivot_table(index=["day", "hour"], columns=["variable", "provider"], values="forecast")
f_piv.columns = [f"{v}_p{p}" for v, p in f_piv.columns]
dv = fc.groupby(["day", "hour", "variable"])[["da_view", "actual", "spread_per_mw"]].first().unstack("variable")
dv.columns = [f"{c}_{v}" for c, v in dv.columns]
H = hr.merge(f_piv.reset_index(), on=["day", "hour"]).merge(dv.reset_index(), on=["day", "hour"])
H = H.merge(raw[["day", "hour", "market.day_ahead_volume_mw", "forecasts.thermal.announced_mw", "forecasts.thermal.available_mw",
                 "diagnostic_nowcast.spread_eur_mwh", "oracle.pnl_eur"]], on=["day", "hour"])
H = H.sort_values(["day", "hour"]).reset_index(drop=True)
H["our_net_f"] = H["our_net"].fillna(0.0)
H["rl_da"] = (H["da_view_load"] - H["da_view_wind"] - H["da_view_solar"]) / 1000.0
H["rl_act"] = (H["actual_load"] - H["actual_wind"] - H["actual_solar"]) / 1000.0
H["th_ann"] = H["forecasts.thermal.announced_mw"] / 1000.0
H["th_avail"] = H["forecasts.thermal.available_mw"] / 1000.0
H["ym"] = H["day"].str[:7]
H["is_run"] = H["day"] >= "2027-05-15"

# Day-level summary table
D = H.groupby("day").agg(
    da_mean=("da", "mean"),
    da_min=("da", "min"),
    da_max=("da", "max"),
    real_mean=("realised", "mean"),
    sp_sum=("spread", "sum"),
    sp_abs=("spread", lambda x: np.abs(x).sum()),
    cw=("c_wind", "sum"),
    cs=("c_solar", "sum"),
    cl=("c_load", "sum"),
    ct=("c_thermal", "sum"),
    cr=("c_residual", "sum"),
    sp_solar=("spread", lambda x: x.iloc[10:15].sum()),
    sp_night=("spread", lambda x: x.iloc[0:6].sum()),
    sp_eve=("spread", lambda x: x.iloc[15:21].sum()),
    da_solar=("da", lambda x: x.iloc[10:15].mean()),
    sol_da=("da_view_solar", lambda x: x.iloc[10:15].mean()/1000.0),
    wnd_da=("da_view_wind", lambda x: x.mean()/1000.0),
    th_ann=("th_ann", "mean"),
    vol=("market.day_ahead_volume_mw", "mean"),
)
D["eqf"] = eqf
D["meow"] = meow
D["us"] = us
D["field"] = field
D["eqf_gap"] = eqf - us
D["meow_gap"] = meow - us
D["is_run"] = D.index >= "2027-05-15"

print("\n=== 2. TOP 12 BEST DAYS & 8 WORST DAYS FOR EQF (RUNAWAY >= 2027-05-15) ===")
Drun = D[D["is_run"]]
cols = ["eqf", "meow", "us", "field", "sp_sum", "sp_solar", "sp_night", "da_solar", "cw", "cs", "cl", "cr"]
print("-- TOP 12 EQF --")
print((Drun.nlargest(12, "eqf")[cols] / np.array([1000,1000,1000,1000,1,1,1,1,1,1,1,1])).round(1).to_string())
print("-- WORST 8 EQF --")
print((Drun.nsmallest(8, "eqf")[cols] / np.array([1000,1000,1000,1000,1,1,1,1,1,1,1,1])).round(1).to_string())

print("\n=== 3. TOP 10 BEST & 6 WORST DAYS FOR MEOW (RUNAWAY >= 2027-05-15) ===")
print("-- TOP 10 MEOW --")
print((Drun.nlargest(10, "meow")[cols] / np.array([1000,1000,1000,1000,1,1,1,1,1,1,1,1])).round(1).to_string())
print("-- WORST 6 MEOW --")
print((Drun.nsmallest(6, "meow")[cols] / np.array([1000,1000,1000,1000,1,1,1,1,1,1,1,1])).round(1).to_string())

# === 4. LIMIT-ORDER / MARKET-MAKING HYPOTHESIS TEST ===
# Does EQF / Meow PnL match a price-contingent book q_h = g(R_hat_h - DA_h) or g(fair - DA_h)?
print("\n=== 4. LIMIT-ORDER / MARKET-MAKING (PRICE-CONTINGENT q_h(DA_h)) TEST ===")
# Build a simple strictly causal R_hat_h using expanding/rolling Ridge on gate-legal physical features + lag-2 bias
# Features: rl_da, rl_da^2, hinges, th_ann, wind/solar/load da_view, hour dummies, dow, sin/cos doy
days_sorted = sorted(H["day"].unique())
day_to_idx = {d: i for i, d in enumerate(days_sorted)}
H["didx"] = H["day"].map(day_to_idx)
dt = pd.to_datetime(H["day"])
H["dow"] = dt.dt.dayofweek
H["doy"] = dt.dt.dayofyear

def build_X(df):
    rl = df["rl_da"].to_numpy()
    th = df["th_ann"].to_numpy()
    ang = 2 * np.pi * df["doy"].to_numpy() / 365.25
    hr_oh = np.eye(24)[df["hour"].to_numpy()]
    return np.column_stack([
        np.ones(len(df)),
        rl, rl**2, np.maximum(0, rl - 15), np.maximum(0, rl - 25), np.maximum(0, rl - 35), np.minimum(0, rl - 5),
        th, df["da_view_wind"].to_numpy()/1000, df["da_view_solar"].to_numpy()/1000, df["da_view_load"].to_numpy()/1000,
        hr_oh, (df["dow"].to_numpy() >= 5).astype(float),
        np.sin(ang), np.cos(ang),
    ])

X_all = build_X(H)
y_real = H["realised"].to_numpy()
y_da = H["da"].to_numpy()

# Walk-forward expanding ridge with lag 2 days (fit on didx <= d-2) for R_hat and D_hat
rhat_wf = np.full(len(H), np.nan)
dhat_wf = np.full(len(H), np.nan)
# Also a fast 21-day trailing causal ridge (adapts to regime/fuel price!)
rhat_roll = np.full(len(H), np.nan)
for d in range(30, len(days_sorted)):
    tr = H["didx"].to_numpy() <= d - 2
    te = H["didx"].to_numpy() == d
    Xtr = X_all[tr]
    mu = Xtr.mean(0); sd = Xtr.std(0); sd[sd < 1e-8] = 1.0
    Xtr_s = (Xtr - mu) / sd; Xtr_s[:, 0] = 1.0
    reg = np.eye(Xtr_s.shape[1]) * 50.0; reg[0, 0] = 0.0
    b_r = np.linalg.solve(Xtr_s.T @ Xtr_s + reg, Xtr_s.T @ y_real[tr])
    b_d = np.linalg.solve(Xtr_s.T @ Xtr_s + reg, Xtr_s.T @ y_da[tr])
    Xte_s = (X_all[te] - mu) / sd; Xte_s[:, 0] = 1.0
    rhat_wf[te] = Xte_s @ b_r
    dhat_wf[te] = Xte_s @ b_d
    # Rolling 30-day bias correction (lag 2) on realised
    tr_recent = (H["didx"].to_numpy() >= d - 16) & (H["didx"].to_numpy() <= d - 2)
    Xrc_s = (X_all[tr_recent] - mu) / sd; Xrc_s[:, 0] = 1.0
    bias = np.mean(y_real[tr_recent] - Xrc_s @ b_r)
    rhat_roll[te] = rhat_wf[te] + bias

H["rhat_wf"] = rhat_wf
H["dhat_wf"] = dhat_wf
H["rhat_roll"] = rhat_roll
# Also D-1 DA price (same hour) and D-1 DA anchored by fundamental change
H["da_prev"] = H.groupby("hour")["da"].shift(1)
H["dhat_prev"] = H.groupby("hour")["dhat_wf"].shift(1)
H["rhat_da1_anchor"] = H["da_prev"] + (H["dhat_wf"] - H["dhat_prev"])

# Check hourly correlation of (fair - DA) with spread!
for col in ["rhat_wf", "rhat_roll", "dhat_wf", "rhat_da1_anchor", "da_prev"]:
    diff = H[col] - H["da"]
    m_pre = (~H["is_run"]) & diff.notna()
    m_run = (H["is_run"]) & diff.notna()
    c_pre = np.corrcoef(diff[m_pre], H["spread"][m_pre])[0, 1]
    c_run = np.corrcoef(diff[m_run], H["spread"][m_run])[0, 1]
    # Simulated MM PnL: q = clip(3 * (fair - da), -180, 180)
    q = np.clip(3.0 * diff, -180, 180)
    pnl_d = (q * H["spread"]).groupby(H["day"]).sum()
    valid = pnl_d.index[pnl_d.index >= days_sorted[30]]
    p_pre = pnl_d.loc[valid[valid < "2027-05-15"]]
    p_run = pnl_d.loc[valid[valid >= "2027-05-15"]]
    corr_eqf_pre = p_pre.corr(eqf.loc[p_pre.index])
    corr_eqf_run = p_run.corr(eqf.loc[p_run.index])
    corr_mw_pre = p_pre.corr(meow.loc[p_pre.index])
    corr_mw_run = p_run.corr(meow.loc[p_run.index])
    print(f"MM({col:15s}): corr(fair-DA,sp) pre={c_pre:+.3f} run={c_run:+.3f} | "
          f"PnL pre={p_pre.mean()/1e3:+5.1f}k run={p_run.mean()/1e3:+5.1f}k | "
          f"corr_EQF pre={corr_eqf_pre:+.3f} run={corr_eqf_run:+.3f} | "
          f"corr_Meow pre={corr_mw_pre:+.3f} run={corr_mw_run:+.3f}")

# Also test pure -DA (static limit ladder around constant P0=45!)
for p0 in [35, 45, 55]:
    q = np.clip(4.0 * (p0 - H["da"]), -180, 180)
    pnl_d = (q * H["spread"]).groupby(H["day"]).sum()
    p_pre = pnl_d.loc[pnl_d.index < "2027-05-15"]
    p_run = pnl_d.loc[pnl_d.index >= "2027-05-15"]
    print(f"StaticMM(P0={p0:2d}     ): "
          f"PnL pre={p_pre.mean()/1e3:+5.1f}k run={p_run.mean()/1e3:+5.1f}k | "
          f"corr_EQF pre={p_pre.corr(eqf.loc[p_pre.index]):+.3f} run={p_run.corr(eqf.loc[p_run.index]):+.3f} | "
          f"corr_Meow pre={p_pre.corr(meow.loc[p_pre.index]):+.3f} run={p_run.corr(meow.loc[p_run.index]):+.3f}")

# Test pure DA-level correlation with spread by hour block!
print("\n=== 5. CORR(DA, SPREAD) AND CORR(R_HAT - DA, SPREAD) BY BLOCK & WINDOW ===")
H["block"] = pd.cut(H["hour"], [-1,5,9,13,19,23], labels=["night","morn","solar","eve","late"])
for wname, mask in [("pre", ~H["is_run"]), ("run", H["is_run"])]:
    sub = H[mask & H["rhat_roll"].notna()]
    rows = []
    for b, g in sub.groupby("block", observed=False):
        rows.append({
            "block": b,
            "mean_da": g["da"].mean(),
            "mean_sp": g["spread"].mean(),
            "sd_sp": g["spread"].std(),
            "skew_sp": g["spread"].skew(),
            "corr_da_sp": g["da"].corr(g["spread"]),
            "corr_rhat_minus_da_sp": (g["rhat_roll"] - g["da"]).corr(g["spread"]),
            "corr_rhat_sp": g["rhat_roll"].corr(g["spread"]),
            "corr_rl_sp": g["rl_da"].corr(g["spread"]),
        })
    print(f"-- {wname} --")
    print(pd.DataFrame(rows).set_index("block").round(3).to_string())

# === 6. CHECK MIDNIGHT JUMPS FOR ALL VARIABLES (WIND, SOLAR, LOAD, THERMAL) ===
print("\n=== 6. MIDNIGHT JUMPS (D 00:00 vs D-1 23:00) & CORR WITH SPREAD / EQF / MEOW ===")
for var in ["wind", "load", "thermal"]:
    if var == "thermal":
        v0 = H.loc[H["hour"]==0].set_index("day")["th_ann"]
        v23 = H.loc[H["hour"]==23].set_index("day")["th_ann"].shift(1)
        jmp = v0 - v23
    else:
        pcols = [f"{var}_p{i}" for i in range(1,5)]
        H[f"{var}_pmean"] = H[pcols].mean(axis=1)
        v0 = H.loc[H["hour"]==0].set_index("day")[f"{var}_pmean"]
        v23 = H.loc[H["hour"]==23].set_index("day")[f"{var}_pmean"].shift(1)
        jmp = v0 - v23
    # Also per-provider midnight jump
    jmp_pnl = (jmp * D["sp_sum"]).dropna()
    c_sp_pre = jmp.loc[D.index < "2027-05-15"].corr(D.loc[D.index < "2027-05-15", "sp_sum"])
    c_sp_run = jmp.loc[D.index >= "2027-05-15"].corr(D.loc[D.index >= "2027-05-15", "sp_sum"])
    c_eqf_run = jmp_pnl.loc[jmp_pnl.index >= "2027-05-15"].corr(eqf.loc[jmp_pnl.index[jmp_pnl.index >= "2027-05-15"]])
    c_mw_run = jmp_pnl.loc[jmp_pnl.index >= "2027-05-15"].corr(meow.loc[jmp_pnl.index[jmp_pnl.index >= "2027-05-15"]])
    print(f"Jump({var:7s}): corr(jmp, sp_sum) pre={c_sp_pre:+.3f} run={c_sp_run:+.3f} | corr(jmp*sp, EQF) run={c_eqf_run:+.3f} | Meow={c_mw_run:+.3f}")

# === 7. PROVIDER ERRORS & BIASES (ADDITIVE + MULTIPLICATIVE + HOUR SHAPE) ===
print("\n=== 7. PROVIDER FORECAST ERRORS (actual - forecast) BY WINDOW ===")
for var in ["wind", "solar", "load"]:
    print(f"-- {var} --")
    for wname, mask in [("pre", ~H["is_run"]), ("run", H["is_run"])]:
        sub = H[mask]
        if var == "solar":
            sub = sub[sub["da_view_solar"] > 100]
        parts = []
        for p in range(1, 5):
            err = sub[f"actual_{var}"] - sub[f"{var}_p{p}"]
            mae = np.abs(err).mean()
            bias = err.mean()
            # Slope of actual on forecast
            b = np.cov(sub[f"actual_{var}"], sub[f"{var}_p{p}"])[0,1] / np.var(sub[f"{var}_p{p}"])
            parts.append(f"p{p}:mae={mae:5.0f},b={bias:+5.0f},sl={b:.3f}")
        err_da = sub[f"actual_{var}"] - sub[f"da_view_{var}"]
        b_da = np.cov(sub[f"actual_{var}"], sub[f"da_view_{var}"])[0,1] / np.var(sub[f"da_view_{var}"])
        parts.append(f"DA:mae={np.abs(err_da).mean():5.0f},b={err_da.mean():+5.0f},sl={b_da:.3f}")
        print(f"  {wname}: " + " | ".join(parts))
