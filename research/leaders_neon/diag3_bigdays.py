"""Diagnostic 3: Forensics on EQF & Meow's biggest win/loss days + R2/hist checks + curve fingerprint check."""
import json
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

f_piv = fc.pivot_table(index=["day", "hour"], columns=["variable", "provider"], values="forecast")
f_piv.columns = [f"{v}_p{p}" for v, p in f_piv.columns]
dv = fc.groupby(["day", "hour", "variable"])[["da_view", "actual"]].first().unstack("variable")
dv.columns = [f"{c}_{v}" for c, v in dv.columns]
H = hr.merge(f_piv.reset_index(), on=["day", "hour"]).merge(dv.reset_index(), on=["day", "hour"])
H = H.merge(raw[["day", "hour", "forecasts.thermal.announced_mw", "forecasts.thermal.available_mw", "market.day_ahead_volume_mw"]], on=["day", "hour"])
H = H.sort_values(["day", "hour"]).reset_index(drop=True)
H["rl_da"] = (H["da_view_load"] - H["da_view_wind"] - H["da_view_solar"]) / 1000.0
H["th_ann"] = H["forecasts.thermal.announced_mw"] / 1000.0

# Compute midnight wind/load/solar jumps & provider deviations
for v in ["wind", "solar", "load"]:
    pcols = [f"{v}_p{i}" for i in range(1,5)]
    H[f"{v}_pmean"] = H[pcols].mean(axis=1)
    H[f"{v}_pstd"] = H[pcols].std(axis=1)
    H[f"{v}_dev_eq"] = H[f"{v}_pmean"] - H[f"da_view_{v}"]

piv = td.pivot(index="day", columns="team", values="pnl")

# Day-level table with rich gate-legal features
w0 = H.loc[H["hour"]==0].set_index("day")["wind_pmean"]
w23 = H.loc[H["hour"]==23].set_index("day")["wind_pmean"].shift(1)
wj = (w0 - w23 - 300.0) / 2300.0

# Also per-provider midnight wind jump
wj_p = {}
for p in range(1, 5):
    p0 = H.loc[H["hour"]==0].set_index("day")[f"wind_p{p}"]
    p23 = H.loc[H["hour"]==23].set_index("day")[f"wind_p{p}"].shift(1)
    wj_p[p] = (p0 - p23) / 1000.0

# Solar day-over-day change and wind day-over-day change
D = H.groupby("day").agg(
    dow=("day", lambda s: pd.Timestamp(s.iloc[0]).day_name()[:3]),
    sp_sum=("spread", "sum"),
    sp_sol=("spread", lambda s: s.iloc[10:15].sum()),
    sp_ngt=("spread", lambda s: s.iloc[0:6].sum()),
    sp_eve=("spread", lambda s: s.iloc[15:21].sum()),
    da_mean=("da", "mean"),
    da_sol=("da", lambda s: s.iloc[10:15].mean()),
    rl_min=("rl_da", "min"),
    rl_mean=("rl_da", "mean"),
    sol_pk=("da_view_solar", lambda s: s.max()/1000.0),
    wnd_mean=("da_view_wind", lambda s: s.mean()/1000.0),
    wnd_deveq=("wind_dev_eq", "mean"),
    sol_deveq=("solar_dev_eq", lambda s: s.iloc[10:15].mean()),
    th_ann=("th_ann", "mean"),
    cw=("c_wind", "sum"),
    cs=("c_solar", "sum"),
    cr=("c_residual", "sum"),
    our_net_sol=("our_net", lambda s: s.iloc[10:15].fillna(0).mean()),
    our_net_all=("our_net", lambda s: s.fillna(0).mean()),
)
D["wj_z"] = wj
for p in range(1,5):
    D[f"wj_p{p}"] = wj_p[p]
D["eqf"] = piv["Els Quantre Fantàstics"] / 1000.0
D["meow"] = piv["Meow"] / 1000.0
D["us"] = piv["bahnaci.cz"] / 1000.0
D["mix"] = piv["Mixstars"] / 1000.0
D["sh"] = piv["Shift Happens"] / 1000.0
D["allm"] = piv["aLLMighty aLLMonds"] / 1000.0

# Implied direction of EQF on big days
focus = ["2027-06-08", "2027-06-11", "2027-06-20", "2027-06-23", "2027-07-03", "2027-07-06",
         "2027-07-07", "2027-07-24", "2027-08-07", "2027-08-17", "2027-08-23", "2027-08-24",
         "2027-08-28", "2027-09-04", "2027-09-06", "2027-09-07", "2027-09-08"]
cols = ["dow", "eqf", "meow", "us", "allm", "mix", "sp_sum", "sp_sol", "rl_min", "sol_pk", "wnd_mean", "wj_z", "wnd_deveq", "sol_deveq"]
print("=== FORENSICS ON KEY RUNAWAY DAYS ===")
print(D.loc[focus, cols].round(1).to_string())

# Check: HOW MUCH OF EQF & MEOW'S RUNAWAY PNL IS EXPLAINED BY MIDNIGHT WIND JUMP (z)?!
print("\n=== CRITICAL CHECK: MIDNIGHT WIND JUMP vs EQF & MEOW (FULL R3, PRE, RUNAWAY) ===")
# Wait: remember in diag1 we computed jmp * sp_sum, NOT jmp * weighted_hourly_spread!
# Let's compute the EXACT midnight wind jump strategy PnL (day w(h) and night w(h)) and check corr with ALL teams!
H["wj_z"] = H["day"].map(wj)
w_day = H["hour"].map(lambda h: 1.0 if h < 12 else 0.5 if h < 18 else 0.0)
H["q_wj_flat"] = np.clip(80.0 * H["wj_z"], -180, 180)
H["q_wj_w"] = np.clip(80.0 * H["wj_z"] * w_day, -180, 180)
# Also solar-hour-only & night-only wind jump
pnl_wj_flat = (H["q_wj_flat"] * H["spread"]).groupby(H["day"]).sum()
pnl_wj_w = (H["q_wj_w"] * H["spread"]).groupby(H["day"]).sum()
for label, s in [("wj_flat", pnl_wj_flat), ("wj_weighted", pnl_wj_w)]:
    for wname, m in [("all", D.index >= "2026-11-24"), ("pre", (D.index >= "2026-11-24") & (D.index < "2027-05-15")), ("run", D.index >= "2027-05-15")]:
        idx = D.index[m]
        print(f"  {label:12s} {wname:3s}: mean={s.loc[idx].mean()/1e3:+6.2f}k t={s.loc[idx].mean()/s.loc[idx].std()*np.sqrt(len(idx)):+5.2f} | "
              f"corr EQF={s.loc[idx].corr(piv.loc[idx,'Els Quantre Fantàstics']):+.3f} "
              f"Meow={s.loc[idx].corr(piv.loc[idx,'Meow']):+.3f} "
              f"us={s.loc[idx].corr(piv.loc[idx,'bahnaci.cz']):+.3f} "
              f"Mix={s.loc[idx].corr(piv.loc[idx,'Mixstars']):+.3f}")

# Check ALL 12 provider-level midnight jumps (wind/load/solar? Wait solar is 0 at midnight, what about wind p1..p4 & load p1..p4?!)
print("\n=== PER-PROVIDER MIDNIGHT JUMPS CORR WITH DAY SPREAD (PRE vs RUN) ===")
for var in ["wind", "load"]:
    for p in range(1, 5):
        v0 = H.loc[H["hour"]==0].set_index("day")[f"{var}_p{p}"]
        v23 = H.loc[H["hour"]==23].set_index("day")[f"{var}_p{p}"].shift(1)
        j = v0 - v23
        c_pre = j.loc[D.index < "2027-05-15"].corr(D.loc[D.index < "2027-05-15", "sp_sum"])
        c_run = j.loc[D.index >= "2027-05-15"].corr(D.loc[D.index >= "2027-05-15", "sp_sum"])
        # Also corr with c_wind / c_load!
        tc = "cw" if var == "wind" else "cl"
        if tc not in D.columns:
            D["cl"] = H.groupby("day")["c_load"].sum()
        cc_pre = j.loc[D.index < "2027-05-15"].corr(D.loc[D.index < "2027-05-15", tc])
        cc_run = j.loc[D.index >= "2027-05-15"].corr(D.loc[D.index >= "2027-05-15", tc])
        print(f"  {var}_p{p} midnight jump: corr(sp_sum) pre={c_pre:+.3f} run={c_run:+.3f} | corr({tc}) pre={cc_pre:+.3f} run={cc_run:+.3f}")

# Check: WHAT ABOUT NONLINEAR / CONVEXITY STRATEGY (q_h = f(rl_da)) CORR WITH EQF & MEOW?!
print("\n=== CONVEXITY / RL_DA REGIME EXPOSURE vs EQF & MEOW ===")
# Hypothesis: buy when rl_da is very low (<4 GW) or very high (>16 GW), sell in the middle (7..14 GW)!
H["q_conv"] = np.where(H["rl_da"] < 4.0, 100.0, np.where(H["rl_da"] > 16.0, 60.0, np.where((H["rl_da"] >= 6.0) & (H["rl_da"] <= 14.5), -60.0, 0.0)))
pnl_conv = (H["q_conv"] * H["spread"]).groupby(H["day"]).sum()
for wname, m in [("all", D.index >= "2026-11-23"), ("pre", D.index < "2027-05-15"), ("run", D.index >= "2027-05-15"), ("jun_aug", (D.index >= "2027-06-01") & (D.index < "2027-09-01")), ("sep", D.index >= "2027-09-01")]:
    idx = D.index[m]
    s = pnl_conv.loc[idx]
    print(f"  ConvexRL {wname:7s}: mean={s.mean()/1e3:+6.2f}k t={s.mean()/s.std()*np.sqrt(len(idx)):+5.2f} | "
          f"corr EQF={s.corr(piv.loc[idx,'Els Quantre Fantàstics']):+.3f} Meow={s.corr(piv.loc[idx,'Meow']):+.3f} us={s.corr(piv.loc[idx,'bahnaci.cz']):+.3f}")

# Check: WHAT ABOUT CURVES on 2027-06-20 and 2027-08-07?!
print("\n=== INSPECT CURVE JSON SCHEMA ===")
c = json.load(open(ROOT / "data/sf_shadow/curves/curves_2027-06-20.json"))
days_c = c["days"]
print("days len:", len(days_c), "keys of day[0]:", list(days_c[0].keys()))
h0 = days_c[0]["hours"][12] if "hours" in days_c[0] else None
if h0:
    print("hour 12 keys:", list(h0.keys()))
    for k in ["clearing_price_eur_mwh", "clearing_volume_mw", "buy_curve", "sell_curve", "demand_curve", "supply_curve"]:
        if k in h0:
            v = h0[k]
            print(f"  {k}:", v[:3] if isinstance(v, list) else v)
