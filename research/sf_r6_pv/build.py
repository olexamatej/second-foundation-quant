"""Stage 1: provider skill-tilt overlay o(h) for live (round-data outlook) and history (outlook_hourly).

w_{tech,p}(D) ∝ 1/EWM-MSE (hl 14 d) over delivery days <= D-2 (settled before gate D-1 12:00).
dev_tech = skill blend - DA_WEIGHTS blend;  o = sum SPREAD_PER_MW[tech] * dev_tech.
Out: out/overlay_live.parquet, out/overlay_hist.parquet.  Run: .venv/bin/python -I research/sf_r6_pv/build.py
"""
import glob
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from bot.features import DA_WEIGHTS, SPREAD_PER_MW  # noqa: E402

OUT = Path(__file__).resolve().parent / "out"
OUT.mkdir(exist_ok=True)
HL = 14.0
TECH = {"wind": "wind_mw", "solar": "solar_mw", "load": "demand_mw"}


def overlay(df):
    """df: index delivery_utc, columns <tech>_forecaster_<p>, realised wind_mw/solar_mw/demand_mw."""
    day = df.index.floor("D")
    res = pd.DataFrame(index=df.index)
    for tech, rc in TECH.items():
        cols = [f"{tech}_forecaster_{p}" for p in range(1, 5)]
        se = df[cols].sub(df[rc], axis=0) ** 2
        dmse = se.groupby(day).mean()
        dmse = dmse.reindex(pd.date_range(dmse.index.min(), dmse.index.max(), freq="D"))
        ew = dmse.ewm(halflife=HL, ignore_na=True, min_periods=7).mean().shift(2)  # through D-2
        w = 1.0 / ew
        w = w.div(w.sum(axis=1), axis=0)
        wh = w.reindex(day).to_numpy()
        skill = np.nansum(wh * df[cols].to_numpy(), axis=1)
        skill[np.isnan(wh).any(axis=1)] = np.nan
        da = df[cols].to_numpy() @ np.asarray(DA_WEIGHTS[tech])
        res[f"dev_{tech}"] = skill - da
        for p in range(4):
            res[f"w_{tech}_{p+1}"] = wh[:, p]
    res["o"] = sum(SPREAD_PER_MW[t] * res[f"dev_{t}"] for t in TECH)
    return res


def live():
    rows, real = {}, {}
    for f in sorted(glob.glob("/tmp/sfrefit_nh/rd_*.json")):
        d = json.load(open(f))
        for o in d["outlook"]:
            rows[pd.Timestamp(o["delivery_utc"]).tz_convert("UTC")] = o
        for r in d["realised_fundamentals"]:
            if r.get("realised_available"):
                real[pd.Timestamp(r["delivery_start"]).tz_convert("UTC")] = r
    o = pd.DataFrame.from_dict(rows, orient="index").sort_index()
    r = pd.DataFrame.from_dict(real, orient="index")[list(TECH.values())]
    df = o.join(r, how="left")
    fc = [c for c in df.columns if "_forecaster_" in c]
    df = df[fc + list(TECH.values())].astype(float)
    print("live outlook hours", len(df), df.index.min(), df.index.max(), "realised coverage", df.wind_mw.notna().mean().round(3))
    return df


def hist():
    H = sorted(glob.glob(str(ROOT / "data/history/*") + "/"))[0]
    o = pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(H + "outlook_hourly/*.parquet"))])
    o = o.set_index(pd.to_datetime(o.delivery_utc, utc=True))
    b = pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(H + "base_truth_15m/*.parquet"))])
    b = b.set_index(pd.to_datetime(b.delivery_utc, utc=True))[list(TECH.values())]
    b = b.groupby(b.index.floor("h")).mean()
    fc = [c for c in o.columns if "_forecaster_" in c]
    return o[fc].astype(float).join(b, how="left")


def check_outlook_vs_feeds(df, day="2025-11-15"):
    """rd outlook should equal the latest pre-gate provider run (data/live_forecasts, gate-filtered)."""
    d = json.load(open(ROOT / f"data/live_forecasts/{day}.json"))
    f = pd.DataFrame(d["forecasts"])
    f["v"] = pd.to_datetime(f.value_date_utc, utc=True)
    f["c"] = pd.to_datetime(f.create_date_utc, utc=True)
    f = f[(f.v >= day) & (f.v < pd.Timestamp(day, tz="UTC") + pd.Timedelta(days=1))]
    last = f[f.c == f.groupby(["technology", "forecaster"]).c.transform("max")]
    hv = last.assign(h=last.v.dt.floor("h")).groupby(["technology", "forecaster", "h"]).value_mw.mean()
    errs = []
    for (tech, fcst, h), v in hv.items():
        col = f"{tech}_{fcst}" if fcst.startswith("forecaster") else f"{tech}_forecaster_{fcst[-1]}"
        if col in df.columns and h in df.index:
            errs.append(abs(df.loc[h, col] - v))
    print(f"outlook vs latest pre-gate run ({day}): n {len(errs)} max |diff| {np.max(errs) if errs else np.nan:.2f} MW, gate {d['gate']}")


if __name__ == "__main__":
    L = live()
    try:
        check_outlook_vs_feeds(L)
    except Exception as e:  # diagnostic only
        print("feed check failed:", e)
    ol = overlay(L)
    ol.to_parquet(OUT / "overlay_live.parquet")
    oh = overlay(hist())
    oh.to_parquet(OUT / "overlay_hist.parquet")
    for nm, x in [("live", ol), ("hist", oh)]:
        print(nm, "o sd %.2f, mean %.2f, nonnull %d" % (x.o.std(), x.o.mean(), x.o.notna().sum()),
              "| dev sd", {t: round(x[f'dev_{t}'].std()) for t in TECH})
    # mean live skill weights by quarter (descriptive)
    wcols = [c for c in ol.columns if c.startswith("w_")]
    print(ol[wcols].groupby(ol.index.to_period("Q")).mean().round(2).T.to_string())
