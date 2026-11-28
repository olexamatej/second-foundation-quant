"""Walk-forward comparison of v1 vs v2 model variants (research only; uses bot/features.gate_frame).

  uv run python bot/_v2_research.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bot import _v1_backtest as bt, _v1_core as v1, _v2_core as v2  # noqa: E402
from bot.features import gate_frame  # noqa: E402

LAM = 50.0


def frame() -> pd.DataFrame:
    hist_dir = sorted((v1.ROOT / "data" / "history").glob("*/prices_hourly"))[0].parent
    g = gate_frame(hist_dir).reset_index()
    g = g.dropna(subset=["realised_price_eur_mwh", "day_ahead_price_eur_mwh"]).reset_index(drop=True)
    days = g["delivery_utc"].dt.floor("D")
    rec = v1.recent_spreads(pd.DataFrame({"delivery_utc": g["delivery_utc"], "spread": g["spread_eur_mwh"]}), days)
    return g.merge(rec, on="delivery_utc", how="left"), hist_dir


def walk(g: pd.DataFrame, start: pd.Timestamp, refit_days: int = 7) -> pd.DataFrame:
    day = g["delivery_utc"].dt.floor("D")
    gate = day - pd.Timedelta(hours=12)
    Xv1 = v1.features(g, v1.providers(g.columns)).to_numpy()
    ys, yd = g["spread_eur_mwh"].to_numpy(), g["day_ahead_price_eur_mwh"].to_numpy()
    cols = ["v1", "struct", "struct_x", "v1s", "v1s_x", "d_hat"]
    out = pd.DataFrame(index=g.index, columns=cols, dtype=float)
    days = sorted(day[day >= start].unique())
    for k in range(0, len(days), refit_days):
        block = days[k:k + refit_days]
        tr = (g["delivery_utc"] < gate[day == block[0]].iloc[0]).to_numpy()
        te = day.isin(block).to_numpy()
        out.loc[te, "v1"] = v1.ridge_predict(v1.ridge_fit(Xv1[tr], ys[tr], LAM), Xv1[te])
        out.loc[te, "d_hat"] = v1.ridge_predict(v1.ridge_fit(Xv1[tr], yd[tr], LAM), Xv1[te])
        for ex, sfx in ((False, ""), (True, "_x")):
            m = v2.fit_structural(g[tr], LAM, ex)
            s_tr = v2.predict_structural(m, g[tr])["s_struct"].to_numpy()
            s_te = v2.predict_structural(m, g[te])["s_struct"].to_numpy()
            out.loc[te, "struct" + sfx] = s_te
            Ftr = v2.final_features(g[tr], s_tr).to_numpy()
            Fte = v2.final_features(g[te], s_te).to_numpy()
            out.loc[te, "v1s" + sfx] = v1.ridge_predict(v1.ridge_fit(Ftr, ys[tr], LAM), Fte)
    return out


def main() -> None:
    g, hist_dir = frame()
    start = pd.Timestamp("2023-07-01", tz="UTC")
    pred = walk(g, start)
    curves = bt.load_curves(hist_dir)
    end = g["delivery_utc"].max() + pd.Timedelta(hours=1)
    m = pred["v1"].notna()
    rows = []
    for c in ["v1", "struct", "struct_x", "v1s", "v1s_x"]:
        corr = np.corrcoef(pred.loc[m, c], g.loc[m, "spread_eur_mwh"])[0, 1]
        p = pd.DataFrame({"s_hat": pred[c], "d_hat": pred["d_hat"]})
        for mw in (20, 180):
            r = bt.settle(g, bt.v1_orders(g, p, mw, 0, "sized", 0), curves)
            rows.append({"model": c, "corr": round(corr, 3), "mw": mw, **bt.summarize(c, r, end)})
    pd.set_option("display.width", 250)
    print(pd.DataFrame(rows).drop(columns="strategy").to_string(index=False))
    pred.assign(delivery_utc=g["delivery_utc"]).to_parquet("/tmp/v2_pred.parquet")


if __name__ == "__main__":
    main()
