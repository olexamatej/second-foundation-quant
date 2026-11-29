"""dayside3_wind build: hourly gate-time wind/solar/load forecast vintages per forecaster, realised fundamentals,
realised spread and our gate Ŝ, history 2023-07..2024-12 and live 2025-01..latest.

  nice .venv/bin/python -I research/dayside3_wind/build.py   -> data/dayside3_wind/hourly.parquet

Disk only, no API. Gate for delivery day D = D-1 12:00 UTC. Forecast vintages for D are issued at D-2 19:00 (v19),
D-1 03:00 (v03), D-1 11:00 (v11); every row used is asserted create_date <= gate.
Sources:
  forecasts  history: data/history/*/forecasts/*.parquet; live: data/live_forecasts/<D>.json (already gate-filtered)
  realised   history: data/history/*/prices_hourly (wind_mw, solar_mw, demand_mw, spread);
             live: /tmp/sfrefit_nh/rd_*.json (realised_fundamentals, market), spread also from data/krejzac/days
  Ŝ          history: data/dayside2_diag/hist_hourly.parquet rec_shat (= v2+ov+drift, daily gate refit);
             live: research/deep_audit/r3_OOS/out/shat_full.parquet s_final (2025-01-01..2026-08-29),
                   then runs/live/shat_final.jsonl s_hat (logged traded Ŝ, aligned rows).
"""
from __future__ import annotations

import glob
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data/dayside3_wind"
OUT.mkdir(parents=True, exist_ok=True)
HIST = Path(glob.glob(str(ROOT / "data/history/*/"))[0])
TECH = ("wind", "solar", "load")
VINT = {19: "v19", 3: "v03", 11: "v11"}


def vintages_frame(fc: pd.DataFrame) -> pd.DataFrame:
    """fc rows (technology, forecaster, create_date_utc, value_date_utc, value_mw) -> hourly wide frame
    columns f'{tech}_{fNN}_{vint}' (MW), index delivery hour."""
    fc = fc.copy()
    fc["t"] = fc.value_date_utc.dt.floor("h")
    fc["D"] = fc.t.dt.floor("D")
    gate = fc.D - pd.Timedelta(hours=12)
    fc = fc[fc.create_date_utc <= gate]
    lag = (fc.D - fc.create_date_utc)  # v11 = 13h, v03 = 21h, v19 = 29h before D
    fc["vint"] = lag.map(lambda x: {pd.Timedelta(hours=13): "v11", pd.Timedelta(hours=21): "v03",
                                    pd.Timedelta(hours=29): "v19"}.get(x))
    fc = fc[fc.vint.notna()]
    fc["f"] = fc.forecaster.str.replace("forecaster_", "f")
    g = fc.groupby(["t", "technology", "f", "vint"]).value_mw.mean().unstack(["technology", "f", "vint"])
    g.columns = [f"{a}_{b}_{c}" for a, b, c in g.columns]
    return g


def hist_forecasts() -> pd.DataFrame:
    fs = sorted(glob.glob(str(HIST / "forecasts/*.parquet")))
    fc = pd.concat([pd.read_parquet(f) for f in fs], ignore_index=True)
    fc = fc[fc.value_date_utc >= pd.Timestamp("2023-06-25", tz="UTC")]
    return vintages_frame(fc)


def live_forecasts() -> pd.DataFrame:
    rows = []
    for f in sorted(glob.glob(str(ROOT / "data/live_forecasts/20*.json"))):
        x = json.load(open(f))
        gate = pd.Timestamp(x["gate"])
        df = pd.DataFrame(x["forecasts"])
        if df.empty:
            continue
        df["create_date_utc"] = pd.to_datetime(df.create_date_utc, utc=True)
        df["value_date_utc"] = pd.to_datetime(df.value_date_utc, utc=True)
        assert (df.create_date_utc <= gate).all(), f
        rows.append(df)
    return vintages_frame(pd.concat(rows, ignore_index=True))


def hist_realised() -> pd.DataFrame:
    fs = sorted(glob.glob(str(HIST / "prices_hourly/*.parquet")))
    p = pd.concat([pd.read_parquet(f) for f in fs], ignore_index=True)
    p = p.set_index("delivery_utc")
    return pd.DataFrame({"wind_act": p.wind_mw, "solar_act": p.solar_mw, "load_act": p.demand_mw,
                         "spread": p.spread_eur_mwh, "da": p.day_ahead_price_eur_mwh,
                         "wind_inst": p.wind_installed_mw, "solar_inst": p.solar_installed_mw})


def live_realised() -> pd.DataFrame:
    rf, mk, inst = {}, {}, {}
    for f in sorted(glob.glob("/tmp/sfrefit_nh/rd_*.json")):
        x = json.load(open(f))
        for r in x["realised_fundamentals"]:
            if r.get("realised_available"):
                rf[pd.Timestamp(r["delivery_start"]).tz_convert("UTC")] = (r["wind_mw"], r["solar_mw"], r["demand_mw"])
        for m in x["market"]:
            t = pd.Timestamp(m["delivery_start"]).tz_convert("UTC")
            if m.get("realised_available") and m.get("spread_eur_mwh") is not None:
                mk[t] = (m["spread_eur_mwh"], m["day_ahead_price_eur_mwh"])
        for o in x["outlook"]:
            inst[pd.Timestamp(o["delivery_start"]).tz_convert("UTC")] = (o.get("wind_installed_mw"), o.get("solar_installed_mw"))
    for f in sorted(glob.glob(str(ROOT / "data/krejzac/days/*.json"))):
        x = json.load(open(f))
        for h in x["hours"]:
            t = pd.Timestamp(h["delivery_utc"]).tz_convert("UTC")
            if t not in mk and h.get("spread_eur_mwh") is not None and h.get("realised_price_eur_mwh") is not None:
                mk[t] = (h["spread_eur_mwh"], h["day_ahead_price_eur_mwh"])
    R = pd.DataFrame.from_dict(rf, orient="index", columns=["wind_act", "solar_act", "load_act"])
    M = pd.DataFrame.from_dict(mk, orient="index", columns=["spread", "da"])
    I = pd.DataFrame.from_dict(inst, orient="index", columns=["wind_inst", "solar_inst"])
    return M.join(R, how="outer").join(I, how="left").sort_index()


def shat() -> pd.Series:
    h = pd.read_parquet(ROOT / "data/dayside2_diag/hist_hourly.parquet")
    h = h[h.index < pd.Timestamp("2024-12-31", tz="UTC")]
    s_h = h["rec_shat"]
    s = pd.read_parquet(ROOT / "research/deep_audit/r3_OOS/out/shat_full.parquet")
    s_l = pd.Series(s.s_final.to_numpy(), index=pd.to_datetime(s.delivery_utc, utc=True))
    lg = {}
    for line in open(ROOT / "runs/live/shat_final.jsonl"):
        r = json.loads(line)
        if not r.get("aligned"):
            continue
        for p, v in zip(r["products"], r["s_hat"]):
            lg[pd.Timestamp(p).tz_convert("UTC")] = v
    s_g = pd.Series(lg).sort_index()
    s_g = s_g[s_g.index > s_l.dropna().index.max()]
    src = pd.concat([pd.Series("hist", s_h.index), pd.Series("r3oos", s_l.index), pd.Series("logged", s_g.index)])
    out = pd.concat([s_h, s_l, s_g]).sort_index()
    return out[~out.index.duplicated(keep="first")], src[~src.index.duplicated(keep="first")]


def main():
    F = pd.concat([hist_forecasts(), live_forecasts()])
    F = F[~F.index.duplicated(keep="last")].sort_index()
    R = pd.concat([hist_realised(), live_realised()])
    R = R[~R.index.duplicated(keep="first")].sort_index()
    s, src = shat()
    H = F.join(R, how="left")
    H["shat"] = s.reindex(H.index)
    H["shat_src"] = src.reindex(H.index)
    H = H[H.index >= pd.Timestamp("2023-07-01", tz="UTC")]
    print(H.shape, H.index.min(), H.index.max())
    print("non-null:", H[["wind_f1_v11", "wind_act", "spread", "shat"]].notna().groupby(H.index.year).mean().round(3))
    H.to_parquet(OUT / "hourly.parquet")


if __name__ == "__main__":
    main()
