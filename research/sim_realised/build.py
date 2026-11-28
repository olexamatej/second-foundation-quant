"""Build the 15-minute history frame for reverse-engineering the realised price (I/O edge)."""
from __future__ import annotations
import glob, sys
from pathlib import Path
import numpy as np, pandas as pd

H = Path(__file__).resolve().parents[2] / "data/history/bf318d540b5eada3e4afe38afe0c48655caa0b6ba33acfc8f43970ff12353c3f"
OUT = Path(__file__).resolve().parent / "out"
W = {"solar": (0.366, 0.069, 0.377, 0.188), "wind": (0.664, 0.212, 0.054, 0.070), "load": (0.25,) * 4}
P = ("forecaster_1", "forecaster_2", "forecaster_3", "forecaster_4")

def cat(c):
    return pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(str(H / c / "*.parquet")))], ignore_index=True)

def blend(o):
    out = pd.DataFrame({"delivery_utc": o["delivery_utc"]})
    for t, w in W.items():
        out[f"{t}_da"] = sum(wi * o[f"{t}_{p}"] for wi, p in zip(w, P))
    out["thermal_ann"] = o["thermal_announced_mw"]
    return out

def main():
    OUT.mkdir(exist_ok=True)
    p = cat("prices_15m"); b = cat("base_truth_15m"); o = cat("outlook_15m")
    f = p.merge(b.drop(columns="delivery_day"), on="delivery_utc").merge(blend(o), on="delivery_utc")
    f["hour_utc"] = f["delivery_utc"].dt.floor("h")
    # hourly DA view (mean of the 4 quarter-hour blends) = what the hourly auction cleared on
    for t in ("solar_da", "wind_da", "load_da"):
        f[t + "_h"] = f.groupby("hour_utc")[t].transform("mean")
    f.to_parquet(OUT / "hist15.parquet")
    print(f.shape, f["delivery_utc"].min(), f["delivery_utc"].max())

if __name__ == "__main__":
    main()
