"""Task 1: decompose our wind-day gap vs the field median (krejzac mirror, from 2025-11-01)."""
import sys; from pathlib import Path; sys.path.insert(0, str(Path(__file__).parent))
import numpy as np, pandas as pd
from load import days_frame, shat, contaminated

D, H, T = days_frame()
BAD = contaminated(H)
print("RAW (incl. second-writer days): gap by driver", D.groupby("driver").gap.sum().round(0).to_dict())
print("EXCLUDED (second writer, %d days): %s" % (len(BAD), sorted(BAD)))
print("excluded days' gap by driver", D[D.day.isin(BAD)].groupby("driver").gap.sum().round(0).to_dict())
D, H, T = D[~D.day.isin(BAD)], H[~H.day.isin(BAD)], T[~T.day.isin(BAD)]
S = shat()
H["shat"] = H["t"].map(S)
H = H.merge(D[["day", "driver", "regime", "gap", "med", "full_buy", "cap"]], on="day")
H["hit"] = np.sign(H.net) == np.sign(H.spread)
H["wsign"] = np.where(H.c_wind > 0, "wind→spread UP (overforecast)", "wind→spread DOWN (underforecast)")
H["wabs"] = pd.cut(H.c_wind.abs(), [-1, 5, 15, 30, 1e9], labels=["<5", "5-15", "15-30", ">30"])
H["wshare"] = H.c_wind.abs() / H[["c_wind", "c_solar", "c_load", "c_thermal", "c_residual"]].abs().sum(1)
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 30)

print("=== day gap (us − median) by driver / regime ===")
print(D.groupby("driver").gap.agg(["count", "sum", "mean"]).round(0))
print(D.groupby(["driver", "regime"]).gap.agg(["count", "sum"]).round(0))
W = H[H.driver == "wind"]; O = H[H.driver != "wind"]
print("\n=== our hourly sign quality: wind days vs other days ===")
for nm, g in [("wind", W), ("other", O)]:
    act = g[g.net.abs() > 1]
    print(nm, "hours", len(g), "hit", round(act.hit.mean(), 3), "pnl", round(g.pnl.sum()),
          "corr(net,spread)", round(g[["net", "spread"]].corr().iloc[0, 1], 3),
          "corr(shat,spread)", round(g[["shat", "spread"]].corr().iloc[0, 1], 3),
          "corr(shat,c_wind)", round(g[["shat", "c_wind"]].corr().iloc[0, 1], 3))
print("\n=== wind days: our PnL by wind-error direction and size ===")
print(W.groupby(["wsign", "wabs"], observed=True).agg(n=("pnl", "size"), pnl=("pnl", "sum"), hit=("hit", "mean"),
      mean_net=("net", "mean"), mean_spread=("spread", "mean"), mean_cw=("c_wind", "mean")).round(2))
print("\n=== wind days: day-level lean. median team implied lean = med/full_buy*cap ===")
dw = D[D.driver == "wind"].copy()
dw["us_net"] = dw.day.map(H.groupby("day").net.sum())
dw["cw_day"] = dw.day.map(H.groupby("day").c_wind.mean())
dw["fb_sign"] = np.sign(dw.full_buy)
print(dw.groupby("regime").agg(n=("gap", "size"), gap=("gap", "sum"), us=("us", "sum"), med=("med", "sum"),
      us_net=("us_net", "mean"), cw=("cw_day", "mean")).round(1))
print("corr(day mean c_wind, full_buy) wind days:", round(dw[["cw_day", "full_buy"]].corr().iloc[0, 1], 3))
print("corr(us_net, full_buy) wind days:", round(dw[["us_net", "full_buy"]].corr().iloc[0, 1], 3))
# split gap into 'side' part vs 'within-day' part: gap = (us − lean_us·FB) + ...
print("\n=== wind days by hour block: our pnl, hit ===")
W2 = W.assign(blk=pd.cut(W.h, [-1, 5, 9, 15, 19, 23], labels=["00-05", "06-09", "10-15", "16-19", "20-23"]))
print(W2.groupby("blk", observed=True).agg(pnl=("pnl", "sum"), hit=("hit", "mean"), net=("net", "mean"),
      spread=("spread", "mean"), cw=("c_wind", "mean")).round(2))
print("\n=== last 30 days ===")
L = D[D.day >= sorted(D.day)[-30]]
print(L.groupby("driver").gap.agg(["count", "sum"]).round(0)); print(L.groupby("regime").gap.agg(["count", "sum"]).round(0))
print(D[D.day.isin(["2026-07-25", "2026-07-27", "2026-07-30"])][["day", "driver", "regime", "us", "med", "rank", "full_buy"]])
# who wins wind days: top teams lean
print("\n=== teams on wind days (from 2025-11-01): pnl, mean implied_avg_mw, sign agreement with full-buy ===")
Tw = T.merge(dw[["day", "full_buy", "regime"]], on="day")
Tw["side"] = np.sign(Tw.pnl) * np.sign(Tw.full_buy)
g = Tw.groupby("team").agg(pnl=("pnl", "sum"), mw=("mw", "mean"), rank=("rank", "mean")).sort_values("pnl", ascending=False)
print(g.round(1).head(22))
for rg in ["one_sided_sell", "one_sided_buy", "mixed"]:
    x = Tw[Tw.regime == rg]
    st = x.groupby("team").pnl.sum().sort_values(ascending=False)
    print(rg, "top5:", [(k, round(v / 1e3)) for k, v in st.head(5).items()], " us:", round(st.get("bahnaci.cz", 0) / 1e3))
print("\nstyles of top-3 teams/day on wind one_sided days:")
x = Tw[(Tw["rank"] <= 3) & Tw.regime.str.startswith("one")]
print(x.groupby(["regime", "style"]).size())
H.to_parquet("/tmp/sf_wind_gap_H.parquet"); D.to_parquet("/tmp/sf_wind_gap_D.parquet")
