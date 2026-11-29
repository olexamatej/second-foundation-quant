"""dayside3_wind features: gate-legal wind-information features per day (and per hour), plus targets.

  .venv/bin/python -I research/dayside3_wind/feats.py  -> data/dayside3_wind/{days,hours}.parquet

Everything known at the gate D-1 12:00 UTC:
  - forecast vintages for D issued D-2 19:00 / D-1 03:00 / D-1 11:00 (4 forecasters each);
  - realised fundamentals and spreads with delivery < D-1 12:00 (the bot already uses D-1 00..11 spreads for lag1).
    Error-persistence features use D-1 00..11 realised wind against the D-1 v11 forecast. Skill weights use days <= D-2.
  - krejzac team results: day D-2 is complete well before the D-1 gate; nothing from krejzac enters a feature.
    Leaders' L_D (krejzac D) is only a TARGET.
Trading hours T = 06..23 UTC. All MW in GW.
"""
from __future__ import annotations

import glob
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
D = ROOT / "data/dayside3_wind"
FS = ("f1", "f2", "f3", "f4")
LEADERS = ("Els Quantre Fantàstics", "fritezovane opice", "Gaians")
C_MAP = {"solar": -19.5, "wind": -19.1, "load": 21.2}  # frozen structural map (dayside2_diag), EUR/MWh per GW
ERA60, ERA180 = pd.Timestamp("2025-07-31", tz="UTC"), pd.Timestamp("2099-01-01", tz="UTC")


def cons(H, tech, v):
    return H[[f"{tech}_{f}_{v}" for f in FS]].mean(axis=1) / 1000.0


def hourly(H: pd.DataFrame) -> pd.DataFrame:
    X = pd.DataFrame(index=H.index)
    for tech in ("wind", "solar", "load"):
        for v in ("v19", "v03", "v11"):
            X[f"{tech[0].upper()}{v[1:]}"] = cons(H, tech, v)
        X[f"{tech[0]}disp"] = H[[f"{tech}_{f}_v11" for f in FS]].std(axis=1, ddof=0) / 1000.0
        X[f"{tech[0]}disp19"] = H[[f"{tech}_{f}_v19" for f in FS]].std(axis=1, ddof=0) / 1000.0
        X[f"{tech[0]}_act"] = H[f"{tech}_act"] / 1000.0
    X["wrev"] = X.W11 - X.W19
    X["wrev_late"] = X.W11 - X.W03
    X["wacc"] = (X.W11 - X.W03) - (X.W03 - X.W19)
    X["wdisp_chg"] = X.wdisp - X.wdisp19
    # forecaster spread structure: median minus mean (outlier direction)
    W = H[[f"wind_{f}_v11" for f in FS]] / 1000.0
    X["wmed_m"] = W.median(axis=1) - W.mean(axis=1)
    for f in FS:
        X[f"W_{f}"] = W[f"wind_{f}_v11"]
    X["RL11"] = X.L11 - X.W11 - X.S11
    X["spread"] = H.spread
    X["shat"] = H.shat
    X["e_w"] = X.w_act - X.W11  # realised wind error vs gate consensus (GW), realised only after delivery
    X["e_s"] = X.s_act - X.S11
    X["e_l"] = X.l_act - X.L11
    X["wind_inst"] = H.wind_inst / 1000.0
    return X


def skill_weights(X: pd.DataFrame) -> pd.DataFrame:
    """Per day D: inverse-MSE weights of each wind forecaster (v11 vs realised), trailing 60 days ending D-2."""
    day = X.index.floor("D")
    se = pd.DataFrame({f: (X[f"W_{f}"] - X.w_act) ** 2 for f in FS}).groupby(day).mean()
    roll = se.rolling(60, min_periods=30).mean().shift(2)  # row D uses days D-61..D-2
    w = 1.0 / roll
    return w.div(w.sum(axis=1), axis=0)


def daily(X: pd.DataFrame) -> pd.DataFrame:
    T = X[(X.index.hour >= 6)]
    day = T.index.floor("D")
    g = T.groupby(day)
    d = g[["spread", "shat", "W19", "W03", "W11", "S11", "L11", "RL11", "wrev", "wrev_late", "wacc", "wdisp",
           "wdisp19", "wdisp_chg", "wmed_m", "sdisp", "ldisp", "e_w", "e_s", "e_l", "wind_inst"]].mean()
    d = d.rename(columns={"spread": "y", "shat": "shm"})
    d["n"] = g.size()
    d["nshat"] = g.shat.count()
    # ramps / intraday shape (gate forecast)
    eve = T[T.index.hour >= 18].groupby(day[T.index.hour >= 18]).W11.mean()
    mor = T[T.index.hour < 12].groupby(day[T.index.hour < 12]).W11.mean()
    d["wramp"] = eve - mor
    d["wramp_max"] = T.groupby(day).W11.apply(lambda s: s.diff().abs().max())
    d["wsd_h"] = g.W11.std()  # intraday variability of the wind forecast
    d["rl_min"] = g.RL11.min()
    mid = T[(T.index.hour >= 10) & (T.index.hour <= 15)]
    md = mid.groupby(mid.index.floor("D"))
    d["ws_mid"] = (md.W11.mean() * md.S11.mean())  # wind x solar overlap at midday (GW^2)
    d["ren_share_mid"] = (md.W11.mean() + md.S11.mean()) / md.L11.mean()
    # anomalies vs trailing 28 days of the gate forecast (known)
    d["wanom"] = d.W11 - d.W11.rolling(28, min_periods=14).mean().shift(1)
    d["wdisp_anom"] = d.wdisp - d.wdisp.rolling(28, min_periods=14).mean().shift(1)
    d["wdisp_x_anom"] = d.wdisp * np.sign(d.wanom)
    d["wdisp_rel"] = d.wdisp / d.W11.clip(lower=0.5)
    # skill-weighted consensus minus equal-weight consensus (weights from days <= D-2)
    w = skill_weights(X)
    Tw = pd.DataFrame({f: T[f"W_{f}"] for f in FS})
    wd = w.reindex(day).to_numpy()
    sk = (Tw.to_numpy() * wd).sum(axis=1) - Tw.mean(axis=1).to_numpy()
    d["wskill"] = pd.Series(sk, index=T.index).groupby(day).mean()
    # error persistence: realised D-1 00..11 wind vs D-1's own gate consensus (known at D-1 12:00)
    M = X[X.index.hour < 12]
    em = M.groupby(M.index.floor("D")).e_w.mean()
    em_late = X[(X.index.hour >= 8) & (X.index.hour < 12)]
    em_late = em_late.groupby(em_late.index.floor("D")).e_w.mean()
    d["ew_d1m"] = em.shift(1, freq="D").reindex(d.index)
    d["ew_d1late"] = em_late.shift(1, freq="D").reindex(d.index)
    full = X.groupby(X.index.floor("D")).e_w.mean()
    d["ew_d2"] = full.shift(2, freq="D").reindex(d.index)
    d["ew_b7"] = full.rolling(7, min_periods=4).mean().shift(2, freq="D").reindex(d.index)  # trailing bias, days <= D-2
    # D-1 morning realised spread (lag1 already uses it) for reference only
    sm = X[X.index.hour < 12].groupby(X[X.index.hour < 12].index.floor("D")).spread.mean()
    d["y_d1m"] = sm.shift(1, freq="D").reindex(d.index)
    # ex-post driver of the day (realised errors x frozen map), descriptive only
    comp = pd.DataFrame({k: (C_MAP[k] * d[f"e_{k[0]}"]).abs() for k in C_MAP})
    d["drv_ex"] = comp.fillna(-1).idxmax(axis=1).where(comp.notna().all(axis=1))
    d["R_wind"] = C_MAP["wind"] * d.e_w
    d["era"] = np.where(d.index < pd.Timestamp("2025-01-01", tz="UTC"), "hist",
                        np.where(d.index < ERA60, "live20", np.where(d.index < ERA180, "live60", "live180")))
    return d


def leaders() -> pd.DataFrame:
    rows = []
    for f in sorted(glob.glob(str(ROOT / "data/krejzac/days/*.json"))):
        x = json.load(open(f))
        if not x.get("complete"):
            continue
        fb = x["benchmarks"]["full_buy_eur"]
        tm = {t["team_name"]: t["pnl_eur"] for t in x["teams"]}
        lead = [tm.get(n) for n in LEADERS]
        if any(v is None for v in lead) or not fb:
            continue
        comp = {k: 0.0 for k in ("wind", "solar", "load", "thermal", "residual")}
        for h in x["hours"]:
            c = h.get("spread_components_eur_mwh") or {}
            for k in comp:
                comp[k] += abs(c.get(k) or 0.0)
        rows.append(dict(day=pd.Timestamp(x["day"], tz="UTC"), fb=fb, L=np.clip(np.mean(lead) / fb, -1.5, 1.5),
                         L_us=np.clip(x["our_team"]["pnl_eur"] / fb, -1.5, 1.5), pnl_lead=np.mean(lead),
                         pnl_us=x["our_team"]["pnl_eur"], cap=x.get("cap_mw"),
                         drv_k=max(comp, key=comp.get)))
    return pd.DataFrame(rows).set_index("day")


def main():
    H = pd.read_parquet(D / "hourly.parquet")
    X = hourly(H)
    d = daily(X)
    d = d.join(leaders(), how="left")
    X.to_parquet(D / "hours.parquet")
    d.to_parquet(D / "days.parquet")
    print(d.groupby("era").size(), d.index.max())


if __name__ == "__main__":
    main()
