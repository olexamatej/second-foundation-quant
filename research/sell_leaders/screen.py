"""Signal screen (no PnL): can gate-legal features flag one-sided sell days? All eras incl. 2023-24 archive.
Sell label for every era = krejzac definition reproduced: share of |spread| mass in negative hours >= 0.9 (buy: <= 0.1);
this matches the krejzac regime label on 988/988 days 2025-01-01..2027-09-15.
Check: agreement with krejzac regime label on 2025-01..latest is printed.

  .venv/bin/python -I research/sell_leaders/screen.py > research/sell_leaders/out_screen.txt
"""
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parents[2]; D = ROOT / "data/sell_leaders"
h = pd.read_parquet(D / "hourly.parquet"); TD = pd.read_parquet(D / "team_days.parquet")
d = h.groupby("day").agg(era=("era", "first"), nneg=("y", lambda s: (s < 0).sum()), npos=("y", lambda s: (s > 0).sum()),
                         ybar=("y", "mean"), n=("y", "size"),
                         negm=("y", lambda s: s.clip(upper=0).abs().sum() / s.abs().sum()))
dd = h[h.h.between(6, 23)].groupby("day").agg(fd=("fd", "mean"), wfd=("wind_fd", "mean"), sfd=("solar_fd", "mean"),
                                              lfd=("load_fd", "mean"), wind=("wind_mean", "mean"), solar=("solar_mean", "mean"),
                                              load=("load_mean", "mean"))
d = d.join(dd); d = d[d.n == 24]
d["sell"] = (d.negm >= 0.9).astype(int); d["buy"] = (d.negm <= 0.1).astype(int)
k = TD.set_index("day").regime
m = d.index.isin(k.index)
print(f"label check vs krejzac (n {m.sum()}): sell agree {np.mean((k.reindex(d.index[m]) == 'one_sided_sell').astype(int).values == d.sell[m].values):.3f}")
d["dt"] = pd.to_datetime(d.index); d = d.set_index("dt")
d["y_l2"] = d.ybar.shift(2)                              # D-2 realised mean spread (complete at gate)
d["sell_l2"] = d.sell.shift(2)
d["wind"] /= 1000; d["solar"] /= 1000; d["load"] /= 1000
d["m7"] = d.ybar.shift(2).rolling(7, min_periods=4).mean()
d["era2"] = np.where(d.index < "2027-05-01", d.era, np.where(d.index < "2027-07-01", "r3b MJ",
                     np.where(d.index < "2027-09-22", "r3c JulSep21", "r3d Sep22-Dec")))
d.loc[d.era2 == "r3", "era2"] = "r3a"


def auc(x, lab):
    ok = np.isfinite(x); x, lab = x[ok], lab[ok]
    r = pd.Series(x).rank().values; n1 = lab.sum(); n0 = len(lab) - n1
    return (r[lab == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0) if n1 and n0 else np.nan


F = {"-fd": -d.fd, "-wfd": -d.wfd, "-sfd": -d.sfd, "-lfd": -d.lfd, "wind": d.wind, "solar": d.solar, "-load": -d.load,
     "-y_l2": -d.y_l2, "sell_l2": d.sell_l2, "-m7": -d.m7}
print("\nAUC for sell-day label (0.5 = none). Positive orientation = higher value -> more sell risk")
rows = []
for e, s in d.groupby("era2"):
    rows.append(dict(era=e, n=len(s), sell_rate=s.sell.mean(), **{k: auc(v[s.index].values, s.sell.values) for k, v in F.items()}))
print(pd.DataFrame(rows).set_index("era").round(3).to_string())
print("\nday fd (06-23 mean, EUR/MWh) quantiles by era")
print(d.groupby("era2").fd.quantile([.1, .25, .5, .75, .9]).unstack().round(1).to_string())
print("\nsell rate and mean day spread by fd bucket (pooled, then by era)")
d["fdb"] = pd.cut(d.fd, [-99, -10, -5, 0, 5, 99])
print(d.groupby(["era2", "fdb"], observed=True).agg(n=("sell", "size"), sell=("sell", "mean"), buy=("buy", "mean"),
                                                    ybar=("ybar", "mean")).round(2).unstack(0).to_string())
print("\ncorr(fd, ybar) by era:", {e: round(np.corrcoef(s.fd, s.ybar)[0, 1], 3) for e, s in d.groupby("era2")})
d.drop(columns="fdb").to_parquet(D / "screen_days.parquet")
