"""Hourly panel of r = spread − Ŝ with gate-known conditioners, history + live. Read-only, no API.

  .venv/bin/python research/dayside_bias/build.py   # -> data/dayside_bias/panel.parquet
Columns: t, day, era (hist|live), S, spread, da, dhat, ref (book reference price), netload, r.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "research/sf_mayjun"))
import cf  # noqa: E402  (sets sys.path for sf_shadow run, livedata, bot)
from cf import sh, ld, rd  # noqa: E402
from bot import backtest as bk, _v1_core as v1  # noqa: E402

OUT = ROOT / "data/dayside_bias"


def hist_panel() -> pd.DataFrame:
    rec = pd.concat([pd.read_parquet(f) for f in sorted((ROOT / "runs/research/sizing/v2rb").glob("rec_*.parquet"))], ignore_index=True)
    rec = rec.drop_duplicates("delivery_utc").sort_values("delivery_utc", ignore_index=True)
    px = bk.load_prices(bk.newest_archive(bk.DEFAULT_HISTORY)).set_index("delivery_utc")[["realised", "da"]]
    o = v1.history_outlook()
    nl = sum(o[f"load_forecaster_{i}"] for i in range(1, 5)) / 4 - sum(o[f"wind_forecaster_{i}"] for i in range(1, 5)) / 4 \
        - sum(o[f"solar_forecaster_{i}"] for i in range(1, 5)) / 4
    t = rec.delivery_utc
    H = pd.DataFrame({"t": t, "S": rec.s_hat.to_numpy(), "dhat": rec.d_hat.to_numpy(), "ref": (rec.d_hat + rec["shift"]).to_numpy(),
                      "da": px.da.reindex(t).to_numpy(), "spread": (px.realised - px.da).reindex(t).to_numpy(),
                      "netload": nl.reindex(t).to_numpy()})
    H["era"] = "hist"
    return H


def live_panel() -> pd.DataFrame:
    F26 = pd.read_parquet(ROOT / "data/sf_shadow/feats.parquet")
    F25 = cf.feats25()
    F = pd.concat([F25[F25.index < F26.index.min()], F26]).sort_index()
    F = F[~F.index.duplicated(keep="last")]
    sp_s = sh.realised_spreads()
    P = sh.Panel(F, sp_s)
    _, mk, _ = ld.round_data()
    rows = []
    for day in P.days:
        f = F[F.index.floor("D") == day]
        if len(f) != 24:
            continue
        gate = sh.gate_of(day)
        dhat = P.F.d_hat[P.F.index < day].to_dict()
        bias, nb = rd.bias(sh.known_da(day), gate, dhat)
        if nb < rd.MIN_HOURS or not np.isfinite(bias) or abs(bias) > rd.MAX_ABS_BIAS:
            bias = 0.0
        S = P.S(day).to_numpy()
        rows.append(pd.DataFrame({"t": f.index, "S": S, "dhat": f.d_hat.to_numpy(), "ref": f.d_hat.to_numpy() + bias,
                                  "da": [(mk.get(t) or {}).get("day_ahead_price_eur_mwh", np.nan) for t in f.index],
                                  "spread": sp_s.reindex(f.index).to_numpy(), "netload": f.netload.to_numpy()}))
    L = pd.concat(rows, ignore_index=True)
    L["era"] = "live"
    return L


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    A = pd.concat([hist_panel(), live_panel()], ignore_index=True)
    A["t"] = pd.to_datetime(A.t, utc=True)
    A["da"] = A.da.astype(float)
    A["day"] = A.t.dt.floor("D")
    A["r"] = A.spread - A.S
    A = A.sort_values("t", ignore_index=True)
    A.to_parquet(OUT / "panel.parquet")
    print(A.groupby("era").agg(n=("r", "size"), d0=("day", "min"), d1=("day", "max"), r=("r", "mean"), S=("S", "mean"),
                               nl_na=("netload", lambda x: x.isna().mean())))


if __name__ == "__main__":
    main()
