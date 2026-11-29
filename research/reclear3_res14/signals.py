"""Candidate overlays (MW per product, day x 24 h), gate-legal: realised data ends D-2, solar = gate provider mean of D.

Panel: data/opp180_night/hourly.parquet (2023-24 history archive + krejzac 2025-01-01..2027-06-28: spread, residual
component, our net), overlaid from 2026-11-23 by the fresh dashboard export /tmp/sf_r3x/data/r3.csv (residual =
spread - wind/solar/load/thermal implied spreads, our net = team.net_energy_mwh). Solar forecasts: allhours.parquet
(2023..2027-02-18) overlaid by r3.csv provider means.

Definitions unchanged from the sources:
  res14  (opp180_dachg b / mid180_mech E1): 2 MW/EUR x mean of (residual - day mean) over the 14 rows ending D-2,
         hours 06-23, traded on D only if mean over the 56 rows ending D-2 of sum_h res14*(spread - day mean) > 0.
  A28    (opp180_night A_res14x2_gate): the same shape, all 24 h, gate = own linear-proxy PnL (K 0.0195, our net)
         summed over the 28 days ending D-2 > 0.
  solar  (opp180_ourpnl): -10 MW/GW x (provider-mean solar forecast D,h - mean of the same hour over D-15..D-2),
         hours 06-19, clip +-40 MW.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
R3CSV = "/tmp/sf_r3x/data/r3.csv"
R3_START = "2026-11-23"
IMPL = [f"forecasts.{c}.implied_spread_eur_mwh" for c in ("wind", "solar", "load", "thermal")]


def panel() -> tuple[pd.DataFrame, dict]:
    X = pd.read_parquet(ROOT / "data/opp180_night/hourly.parquet")[["day", "h", "spread", "c_residual", "our_net"]]
    r = pd.read_csv(R3CSV, usecols=["delivery_utc", "market.spread_eur_mwh", "team.net_energy_mwh",
                                    "forecasts.solar.forecasters_mw", *IMPL])
    r = r.dropna(subset=["market.spread_eur_mwh"])
    V = pd.DataFrame({"day": r.delivery_utc.str[:10], "h": r.delivery_utc.str[11:13].astype(int),
                      "spread": r["market.spread_eur_mwh"], "c_residual": r["market.spread_eur_mwh"] - r[IMPL].sum(axis=1),
                      "our_net": r["team.net_energy_mwh"].fillna(0.0),
                      "sol": [np.mean(json.loads(x)) if isinstance(x, str) else np.nan
                              for x in r["forecasts.solar.forecasters_mw"]]})
    V = V[V.groupby("day").h.transform("size") == 24]
    m = X.merge(V, on=["day", "h"], suffixes=("_k", "_v"))
    check = dict(overlap_h=len(m), d_spread=float((m.spread_k - m.spread_v).abs().max()),
                 d_resid=float((m.c_residual_k - m.c_residual_v).abs().max()),
                 d_net=float((m.our_net_k.fillna(0) - m.our_net_v).abs().max()), r3_last=V.day.max())
    X = X[X.day < R3_START]
    X = X[X.groupby("day").h.transform("size") == 24]
    P = pd.concat([X, V.drop(columns="sol")], ignore_index=True)
    A = pd.read_parquet(ROOT / "data/lead180_reverse/allhours.parquet")[["day", "h", "solar_fc"]]
    A["day"] = A.day.astype(str).str[:10]
    sol = pd.concat([A[A.day < R3_START].rename(columns={"solar_fc": "sol"}), V[["day", "h", "sol"]]])
    P = P.merge(sol, on=["day", "h"], how="left")
    return P, check


def overlays(P: pd.DataFrame) -> dict[str, pd.DataFrame]:
    days = pd.date_range(P.day.min(), P.day.max()).strftime("%Y-%m-%d")
    piv = lambda c: P.pivot(index="day", columns="h", values=c).reindex(index=days, columns=range(24))
    Y, RES, N, SOL = piv("spread"), piv("c_residual"), piv("our_net").fillna(0.0), piv("sol")
    H = np.arange(24)
    DAYH, SOLH = (H >= 6).astype(float), ((H >= 6) & (H <= 19)).astype(float)
    DV = Y.sub(Y.mean(axis=1), axis=0)
    RDV = RES.sub(RES.mean(axis=1), axis=0)
    res14 = RDV.shift(2).rolling(14, min_periods=7).mean().fillna(0.0)
    g56 = pd.Series(np.nansum(res14.values * DV.values, 1), index=days).shift(2).rolling(56, min_periods=10).mean()
    res = 2.0 * res14.mul((g56 > 0).astype(float), axis=0) * DAYH
    raw_all = 2.0 * res14
    K = 0.0195
    pnl = ((raw_all * (Y + K * N)).sum(axis=1) - K * ((N + raw_all) ** 2 - N ** 2).sum(axis=1)).where(Y.notna().all(axis=1))
    g28 = pnl.fillna(0).shift(2).rolling(28, min_periods=10).sum() > 0
    a28 = raw_all.mul(g28.astype(float), axis=0)
    dev = SOL - SOL.shift(2).rolling(14, min_periods=7).mean()
    sol = (-10.0 * dev / 1000.0).clip(-40, 40).fillna(0.0) * SOLH
    return {"res14": res, "A28": a28, "solar": sol, "solar+res14": sol + res,
            "_Y": Y, "_N": N, "_gate56": (g56 > 0).astype(float).to_frame("g"), "_gate28": g28.astype(float).to_frame("g")}


def long(dq: pd.DataFrame) -> pd.Series:
    s = dq.stack()
    s.index = s.index.set_names(["day", "h"])
    return s
