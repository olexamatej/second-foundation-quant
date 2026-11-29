"""Hourly panel for the solar hunt from mirror CSVs in /tmp/sfk (no game API). Writes panel.parquet."""
import json
import numpy as np
import pandas as pd

S = "/tmp/sfk/"


def arr(col):
    return np.array([json.loads(v) if isinstance(v, str) else [np.nan] * 4 for v in col], float)


def load(p):
    d = pd.read_csv(S + p, low_memory=False)
    t = pd.to_datetime(d.delivery_utc, utc=True)
    o = pd.DataFrame({"t": t})
    o["s"] = d["market.spread_eur_mwh"]
    o["q0"] = d["team.net_energy_mwh"]
    o["cap"] = d.get("capacity_phase_mw", np.nan)
    o["sd"] = d["forecasts.solar.da_view_mw"]
    o["sa"] = d["forecasts.solar.realised_mw"]
    o["wd"] = d["forecasts.wind.da_view_mw"]
    o["wa"] = d["forecasts.wind.realised_mw"]
    sp = arr(d["forecasts.solar.forecasters_mw"])
    wp = arr(d["forecasts.wind.forecasters_mw"])
    for i in range(4):
        o[f"sp{i}"] = sp[:, i]
        o[f"wp{i}"] = wp[:, i]
    return o


d = pd.concat([load(f) for f in ["full_r2.csv", "full_r3.csv", "r3_live.csv", "r3_tail.csv"]])
d = d.drop_duplicates("t", keep="last").sort_values("t")
ld = pd.concat([pd.read_csv(S + f"load_{r}.csv") for r in ["r2", "r3"]])
ld["t"] = pd.to_datetime(ld.delivery_utc, utc=True)
ld = ld.drop_duplicates("t", keep="last").set_index("t")
d = d.set_index("t")
d["ld"] = ld["forecasts.load.da_view_mw"]
d["la"] = ld["forecasts.load.realised_mw"]
d = d.reset_index()
d["day"] = d.t.dt.strftime("%Y-%m-%d")
d["h"] = d.t.dt.hour
d["m"] = d.t.dt.strftime("%Y-%m")
d.to_parquet("panel.parquet")
print(d.t.min(), d.t.max(), len(d), d.s.notna().sum(), d.q0.notna().sum(), d.la.notna().sum())
