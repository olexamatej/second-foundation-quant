"""Decompose zero-team DA curves into components (renewables, thermal units, inflexible + elastic demand).

Writes out/hourly.parquet (one row per hour) and out/units.parquet (one row per thermal supply step).
Run: uv run python -I research/sim_curves/extract.py
"""
from __future__ import annotations
import glob
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
H = next((ROOT / "data/history").iterdir())
OUT = Path(__file__).parent / "out"
CAP = 1200.0


def load(cat: str) -> pd.DataFrame:
    return pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(str(H / cat / "*.parquet")))], ignore_index=True)


def ongrid(p):
    return np.abs(p * 10 - np.round(p * 10)) < 1e-6


def main():
    c = load("day_ahead_curves")
    c = c.sort_values(["delivery_utc", "price_eur_mwh"]).reset_index(drop=True)
    g = c.groupby("delivery_utc", sort=False)
    c["dS"] = g.cumulative_supply_mw.diff().fillna(c.cumulative_supply_mw)
    c["dD"] = c.cumulative_demand_mw - g.cumulative_demand_mw.shift(-1).fillna(0.0)
    p = c.price_eur_mwh.to_numpy()
    on = ongrid(p)
    res = (c.dS > 1e-9) & (p <= 0) & on
    th = (c.dS > 1e-9) & ~on
    other_s = (c.dS > 1e-9) & ~res & ~th
    cap = (c.dD > 1e-9) & (p >= CAP - 1e-9)
    el = (c.dD > 1e-9) & ~cap
    c["k"] = np.select([res, th, other_s, cap, el], ["res", "th", "oth", "cap", "el"], "")
    hourly = pd.DataFrame({
        "res_mw": c.dS.where(res, 0).groupby(c.delivery_utc).sum(),
        "th_mw": c.dS.where(th, 0).groupby(c.delivery_utc).sum(),
        "oth_mw": c.dS.where(other_s, 0).groupby(c.delivery_utc).sum(),
        "cap_mw": c.dD.where(cap, 0).groupby(c.delivery_utc).sum(),
        "el_mw": c.dD.where(el, 0).groupby(c.delivery_utc).sum(),
        "n_th": th.groupby(c.delivery_utc).sum(),
        "res_minp": c.price_eur_mwh.where(res).groupby(c.delivery_utc).min(),
        "el_wavg_p": (c.price_eur_mwh * c.dD).where(el, 0).groupby(c.delivery_utc).sum(),
    })
    hourly["el_wavg_p"] /= hourly.el_mw
    hourly.to_parquet(OUT / "hourly_curves.parquet")
    units = c.loc[th, ["delivery_utc", "price_eur_mwh", "dS"]].reset_index(drop=True)
    units.to_parquet(OUT / "units.parquet")
    elastic = c.loc[el, ["delivery_utc", "price_eur_mwh", "dD"]].reset_index(drop=True)
    elastic.to_parquet(OUT / "elastic.parquet")
    resteps = c.loc[res, ["delivery_utc", "price_eur_mwh", "dS"]].reset_index(drop=True)
    resteps.to_parquet(OUT / "res_steps.parquet")
    print(hourly.describe().T.to_string())


if __name__ == "__main__":
    main()
