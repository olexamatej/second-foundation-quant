"""Shared hourly frame for the solar-exposure study (mirror CSVs only)."""
import json, numpy as np, pandas as pd
SFK = "/tmp/sfk/"
def _load(p):
    d = pd.read_csv(SFK + p, low_memory=False); t = pd.to_datetime(d.delivery_utc, utc=True)
    o = pd.DataFrame({"t": t, "day": t.dt.strftime("%Y-%m-%d"), "h": t.dt.hour, "m": t.dt.strftime("%Y-%m")})
    o["s"] = d["market.spread_eur_mwh"]; o["da"] = d["market.day_ahead_price_eur_mwh"]
    o["rt"] = d.get("market.realised_price_eur_mwh", o.da + o.s)
    o["q0"] = d["team.net_energy_mwh"].fillna(0); o["pnl"] = d["team.pnl_eur"]
    o["sd"] = d["forecasts.solar.da_view_mw"]; o["sa"] = d["forecasts.solar.realised_mw"]
    o["wd"] = d["forecasts.wind.da_view_mw"]; o["wa"] = d["forecasts.wind.realised_mw"]
    arr = np.array([json.loads(x) if isinstance(x, str) else [np.nan]*4 for x in d["forecasts.wind.forecasters_mw"]], float)
    for i in range(4): o[f"w{i+1}"] = arr[:, i]
    return o
def frame():
    d = pd.concat([_load("full_r2.csv"), _load("full_r3.csv"), _load("r3_live.csv")]).drop_duplicates(["day", "h"], keep="last")
    d = d.sort_values(["day", "h"]).reset_index(drop=True)
    d["rt"] = d.rt.fillna(d.da + d.s)
    d["se"] = (d.sa - d.sd) / 1000.0
    d["cap"] = np.where(d.day >= "2026-11-23", 180.0, 60.0)
    # 14 / 7 day hour shape ending D-2 (as bot.strategy.hour_shape)
    P = d.pivot(index="day", columns="h", values="s"); P.index = pd.to_datetime(P.index)
    full = P.notna().sum(1) >= 20
    rel = P.sub(P.mean(1), axis=0).where(full)
    def shape(n):
        return rel.rolling(f"{n}D", min_periods=max(5, n//2)).mean().shift(2, freq="D").reindex(P.index)
    for n in (14, 7, 28):
        S = shape(n).stack().rename(f"sh{n}").reset_index(); S["day"] = S.day.dt.strftime("%Y-%m-%d")
        d = d.merge(S, on=["day", "h"], how="left")
    # midnight wind jump z
    W = [f"w{i}" for i in range(1, 5)]
    h0 = d[d.h == 0].set_index("day")[W]; h23 = d[d.h == 23].set_index("day")[W].shift(1)
    z = ((h0 - h23.reindex(h0.index)).mean(1) - 300) / 2300
    d["jz"] = d.day.map(z).fillna(0.0)
    d["jw"] = np.where(d.h < 12, 1.0, np.where(d.h < 18, 0.5, 0.0))
    # solar regime features, causal (realised known with lag >= 2 days): 21 d midday window ending D-2
    mid = d[d.h.between(8, 15)]
    g = mid.groupby("day").agg(sa=("sa", "mean"), se_sd=("se", "std"), se=("se", "mean"))
    g.index = pd.to_datetime(g.index)
    q90 = mid.assign(day=pd.to_datetime(mid.day)).set_index("day").sa.groupby(level=0).quantile(.9)
    feat = pd.DataFrame({"sol_q90_21": q90.rolling("21D").quantile(.9).shift(2, freq="D"),
                         "se_vol_21": g.se.rolling("21D").std().shift(2, freq="D")}).reindex(g.index)
    feat.index = feat.index.strftime("%Y-%m-%d")
    d = d.join(feat, on="day")
    return d
