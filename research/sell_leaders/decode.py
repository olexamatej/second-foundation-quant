"""What Els and Meow do on one-sided sell days vs other days, in every era (r1/r2/r3), and how it relates to fd.

  .venv/bin/python -I research/sell_leaders/decode.py > research/sell_leaders/out_decode.txt
"""
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parents[2]; D = ROOT / "data/sell_leaders"
h = pd.read_parquet(D / "hourly.parquet"); T = pd.read_parquet(D / "days.parquet")
TEAMS = {"Els Quantre Fantàstics": "Els", "Meow": "Meow", "bahnaci.cz": "us"}
T = T[T.team.isin(TEAMS)].assign(tm=lambda x: x.team.map(TEAMS))
era = lambda d: np.select([d < "2025-07-31", d < "2026-11-23", d < "2027-05-01", d < "2027-07-01", d < "2027-09-22"],
                          ["r1 20MW", "r2 60MW", "r3a Nov-Apr", "r3b May-Jun", "r3c Jul-Sep21"], "r3d Sep22-Dec")
T["era"] = era(T.day)
P = T.pivot_table(index=["day", "era", "regime", "cap"], columns="tm", values=["pnl", "imp"]).reset_index()
P.columns = ["_".join(c).strip("_") for c in P.columns]
# day features (gate): fd mean 06-23 (EUR/MWh), wind/solar level (GW), our realised mean net (MW)
day = h[h.h.between(6, 23)].groupby("day").agg(fd=("fd", "mean"), wind=("wind_mean", "mean"), solar=("solar_mean", "mean"),
                                               ybar=("y", "mean"), q=("q", "mean"))
day[["wind", "solar"]] /= 1000
P = P.merge(day, left_on="day", right_index=True, how="left")

pd.set_option("display.width", 200)
print("Data: krejzac days", P.day.min(), "..", P.day.max(), "| implied_avg_mw = team's implied mean MW (signed), cap-scaled below as % cap")
for t in ("Els", "Meow", "us"):
    P[f"impc_{t}"] = 100 * P[f"imp_{t}"] / P.cap
g = P.groupby(["era", "regime"])
print("\n== mean day PnL (EUR) and implied MW as % of cap, by era x regime")
print(g.agg(n=("day", "size"), pnl_Els=("pnl_Els", "mean"), pnl_Meow=("pnl_Meow", "mean"), pnl_us=("pnl_us", "mean"),
            impc_Els=("impc_Els", "mean"), impc_Meow=("impc_Meow", "mean"), impc_us=("impc_us", "mean"),
            fd=("fd", "mean"), wind=("wind", "mean")).round(1).to_string())

print("\n== side right on one-sided days (sign implied == sign day mean spread), share")
os_ = P[P.regime != "mixed"]
for t in ("Els", "Meow", "us"):
    os_[f"hit_{t}"] = np.sign(os_[f"imp_{t}"]) == np.sign(os_.ybar)
print(os_.groupby(["era", "regime"])[[f"hit_{t}" for t in ("Els", "Meow", "us")]].mean().round(2).to_string())

print("\n== does fd (gate) explain their implied MW? OLS impc ~ fd(per 10 EUR) + wind(GW) + q_us(%cap), by era (HC t)")


def ols(y, X):
    X = np.c_[np.ones(len(X)), X]; b = np.linalg.lstsq(X, y, rcond=None)[0]; e = y - X @ b
    XtX = np.linalg.inv(X.T @ X); V = XtX @ (X.T * e ** 2) @ X @ XtX
    return b, b / np.sqrt(np.diag(V))


for e_, s in P.groupby("era"):
    s = s.dropna(subset=["fd", "impc_Els", "impc_Meow"])
    X = np.c_[s.fd / 10, s.wind, 100 * s.q / s.cap]
    for t in ("Els", "Meow"):
        b, tt = ols(s[f"impc_{t}"].values, X)
        print(f"  {e_:14s} {t:5s} n{len(s):4d} const {b[0]:+6.1f} ({tt[0]:+.1f}) fd {b[1]:+6.1f} ({tt[1]:+.1f}) "
              f"wind {b[2]:+5.1f} ({tt[2]:+.1f}) us {b[3]:+5.2f} ({tt[3]:+.1f})")

print("\n== sell days: Els/Meow implied %cap split by gate fd sign (fd<0 = providers below DA view on net long -> bearish)")
for e_, s in P[P.regime == "one_sided_sell"].groupby("era"):
    for lab, m in (("fd<0", s.fd < 0), ("fd>=0", s.fd >= 0)):
        x = s[m]
        print(f"  {e_:14s} {lab:6s} n{len(x):3d} Els {x.impc_Els.mean():+6.1f}% pnl {x.pnl_Els.mean():+8,.0f} | "
              f"Meow {x.impc_Meow.mean():+6.1f}% pnl {x.pnl_Meow.mean():+8,.0f} | us {x.impc_us.mean():+6.1f}% pnl {x.pnl_us.mean():+8,.0f}")

print("\n== excess short of leaders on sell days vs their own non-sell days (pp of cap), r3 by month")
r3 = P[P.day >= "2026-11-23"].copy(); r3["m"] = r3.day.str[:7]; r3["sell"] = r3.regime == "one_sided_sell"
print(r3.groupby(["m", "sell"]).agg(n=("day", "size"), Els=("impc_Els", "mean"), Meow=("impc_Meow", "mean"),
                                       us=("impc_us", "mean"), fd=("fd", "mean")).round(1).unstack().to_string())
P.to_parquet(D / "team_days.parquet")
