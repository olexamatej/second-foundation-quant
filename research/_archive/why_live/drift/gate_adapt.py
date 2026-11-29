"""Gate-available level predictors of D's daily mean spread: D-1 00-11 mean (v2r), 7-day mean of D-2..D-8 (v2 recent_d7), EWMA."""
import sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).parent))
from drift import load, sets, daily

h, l = load(); S = sets(h, l)
# live needs history tail for lags: prepend history daily means
dh, dl = daily(h), daily(l)
both = pd.concat([dh, dl]).asfreq("D")
both["am1"] = both.am.shift(1)
both["d7"] = both.m.rolling(7, min_periods=3).mean().shift(2)
# EWMA over days <=D-2 plus D-1 am as a partial day
both["ew"] = both.m.ewm(halflife=5, ignore_na=True).mean().shift(2)
def fit(df, cols):
    df = df.dropna(subset=["m"] + cols); A = np.c_[np.ones(len(df)), df[cols].values]
    b, *_ = np.linalg.lstsq(A, df.m.values, rcond=None); e = df.m.values - A @ b
    return np.round(b, 3), round(1 - e.var() / df.m.var(), 3), len(df)
masks = {"hist all": both.index < "2025-01-01", "hist JF": (both.index < "2025-01-01") & both.index.month.isin([1, 2]), "live": both.index >= "2025-01-01"}
for k, m in masks.items():
    sub = both[m]
    for cols in (["am1"], ["d7"], ["ew"], ["am1", "d7"], ["am1", "ew"]):
        print(k, cols, "coef[c,..]", *fit(sub, cols))
# out-of-sample on live with history-fitted coefficients: MAE/RMSE of daily mean vs zero/constant
hist = both[masks["hist all"]]; live = both[masks["live"]].dropna(subset=["m"])
for cols in (["am1"], ["am1", "d7"], ["am1", "ew"]):
    hh = hist.dropna(subset=["m"] + cols); A = np.c_[np.ones(len(hh)), hh[cols].values]
    b, *_ = np.linalg.lstsq(A, hh.m.values, rcond=None)
    p = np.c_[np.ones(len(live)), live[cols].values] @ b
    print("live OOS hist-fit", cols, np.round(b, 3), "rmse", round(np.sqrt(((live.m - p) ** 2).mean()), 2),
          "mean err", round((live.m - p).mean(), 2), "| rmse of 0:", round(np.sqrt((live.m ** 2).mean()), 2))
