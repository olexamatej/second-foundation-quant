"""Break our hourly PnL and oracle gap down by hour block, side, driver, size, fill status, weekday, month; r2 vs r3.

EUR/d = bucket PnL summed per day / number of days in the round; t = day-clustered t of the per-day bucket sum.
"""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
H = pd.read_parquet(ROOT / "data/lead180_oracle/hourly.parquet")
H["pnl"] = H.pnl.astype(float)
H["net"] = H.net.astype(float)
H = H[H.y.notna()]
H["side"] = np.where(H.net > 0, "buy", np.where(H.net < 0, "sell", "flat"))
H.loc[H.net.isna(), "side"] = "off"
H["block"] = pd.cut(H.hour, [-1, 5, 9, 14, 18, 23], labels=["00-05", "06-09", "10-14", "15-18", "19-23"])
H["absn"] = H.net.abs()
H["capfrac"] = H.absn / H.cap
H["size"] = pd.cut(H.capfrac, [-0.01, 0.0001, 0.05, 0.15, 0.3, 0.6, 1.01], labels=["0", "<5%", "5-15%", "15-30%", "30-60%", ">60%"])
H["month"] = H.day.str[:7]
H["wd"] = pd.to_datetime(H.day).dt.dayofweek
H["right"] = np.sign(H.net) == np.sign(H.y)


def tday(g: pd.DataFrame, days: pd.Index) -> tuple[float, float]:
    s = g.groupby("day").pnl.sum().reindex(days, fill_value=0.0)
    return s.mean(), s.mean() / s.std(ddof=1) * np.sqrt(len(s)) if s.std() > 0 else np.nan


def table(col: str) -> pd.DataFrame:
    out = []
    for rnd, g in H.groupby("rnd"):
        days = pd.Index(sorted(g.day.unique()))
        for k, gg in g.groupby(col, observed=True):
            m, t = tday(gg, days)
            out.append(dict(rnd=rnd, **{col: k}, hours_per_d=len(gg) / len(days), eur_d=m, t=t,
                            absMW=gg.absn.mean(), hit=gg.loc[gg.side.isin(["buy", "sell"]), "right"].mean(),
                            oracle_d=gg.oracle.sum() / len(days)))
    return pd.DataFrame(out).set_index(["rnd", col]).round(2)


if __name__ == "__main__":
    pd.set_option("display.width", 200)
    for c in ["block", "side", "driver", "size", "wd", "month"]:
        print(f"\n=== by {c}")
        print(table(c).to_string())
    H["block_side"] = H.block.astype(str) + "/" + H.side
    print("\n=== by block x side")
    print(table("block_side").to_string())
    r3 = H[H.rnd == "r3"]
    print("\n=== r3 by VM fill_status")
    days = pd.Index(sorted(r3.day.unique()))
    for k, gg in r3.groupby("fill_status"):
        print(k, len(gg), round(tday(gg, days)[0]), round(tday(gg, days)[1], 2), round(gg.absn.mean(), 1))
    print("\n=== r3 by VM spread_side x our side (EUR/d)")
    print((r3.pivot_table(index="spread_side", columns="side", values="pnl", aggfunc="sum") / len(days)).round(0))
    print((r3.pivot_table(index="spread_side", columns="side", values="pnl", aggfunc="count") / len(days)).round(2))


def by_abs_spread() -> None:
    H["ybkt"] = pd.cut(H.y.abs(), [0, 10, 30, 60, 1e9], labels=["<10", "10-30", "30-60", ">=60"])
    print("\n=== by |spread| bucket")
    print(table("ybkt").to_string())
    # day-level: our day net vs day mean spread on trend days (|ybar|>=30)
    D = H[H.side != "off"].groupby(["rnd", "day"]).agg(ybar=("y", "mean"), nbar=("net", "mean"), pnl=("pnl", "sum"))
    D["trend"] = D.ybar.abs() >= 30
    print("\n=== trend days (|day-mean spread| >= 30): count, our mean pnl, P(sign nbar = sign ybar)")
    print(D.groupby(["rnd", "trend"]).apply(lambda g: pd.Series(dict(n=len(g), pnl=g.pnl.mean(),
          hit=(np.sign(g.nbar) == np.sign(g.ybar)).mean(), absn=g.nbar.abs().mean()))).round(2).to_string())


by_abs_spread()
