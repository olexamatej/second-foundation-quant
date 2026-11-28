"""Walk-forward comparison of D-hat sources on history: v2 ridge (model['da']), fuel ridge (bot/fuel_live), curve model.
Writes out/dhat_hist.parquet. Run after budget.py."""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
import pandas as pd
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from bot import _v1_core as v1, _v2_core as v2, strategy_v2, fuel_live  # noqa: E402

OUT = Path(__file__).parent / "out"


def main():
    a = v2.training_arrays()
    t = pd.to_datetime(a["t"], utc=True)
    fu = v2.history_frame().reindex(t)
    costs = fuel_live.fuel_costs(fu[[f"{f}_px" for f in fuel_live.FUELS]].to_numpy())
    FF = np.column_stack([a["F"], costs])
    ridge = np.full(len(t), np.nan); fuel = np.full(len(t), np.nan)
    months = pd.date_range("2023-04-01", "2025-01-01", freq="MS", tz="UTC")
    for m0, m1 in zip(months[:-1], months[1:]):
        cut = (m0 - pd.Timedelta(hours=12)).value
        tr = a["t"] < cut
        te = (t >= m0) & (t < m1)
        if te.sum() == 0:
            continue
        ridge[te] = v1.ridge_predict(v1.ridge_fit(a["F"][tr], a["d"][tr], strategy_v2.LAM), a["F"][te])
        ok = tr & np.isfinite(FF).all(1)
        fuel[te] = v1.ridge_predict(v1.ridge_fit(FF[ok], a["d"][ok], strategy_v2.LAM), FF[te])
    df = pd.DataFrame({"da": a["d"], "s": a["s"], "ridge": ridge, "fuel": fuel}, index=t)
    b = pd.read_parquet(OUT / "budget_lag2.parquet")
    df = df.join(b[["pred", "imp_buy_pred", "imp_sell_pred", "imp_buy_true", "imp_sell_true"]], how="inner").dropna()
    df.to_parquet(OUT / "dhat_hist.parquet")
    print("hours", len(df), df.index.min(), df.index.max())
    for c in ["ridge", "fuel", "pred"]:
        e = df[c] - df.da
        print(f"{c:6s} bias {e.mean():6.2f} MAE {e.abs().mean():6.2f} RMSE {np.sqrt((e**2).mean()):6.2f} med {e.abs().median():5.2f}")
    # does DA - Dhat predict the spread? (fill-selection value)
    for c in ["ridge", "pred"]:
        x = df.da - df[c]
        print(c, "corr(DA-Dhat, spread)", round(np.corrcoef(x, df.s)[0, 1], 3))


if __name__ == "__main__":
    main()
