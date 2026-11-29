"""(1) live monthly PnL us vs rivals; (2) history: monthly (v2rs - best proxy) @180 vs monthly mean spread and a
gate-legal regime flag (mean spread D-2..D-15 < thr) -> per-day gap by regime. Writes out/regime.txt.

  .venv/bin/python research/rival_proxy/regime.py
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent)); sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from load import RIVALS, SHORT, teams  # noqa: E402
from monthly import daily, TEAMS  # noqa: E402
from bot import backtest as bk  # noqa: E402

R = Path(__file__).resolve().parent / "out"
lines = []
P = teams(); P = P[P["settled"] == 24]
lm = (P[RIVALS + ["bahnaci.cz"]].groupby(P.index.str[:7]).sum() / 1e3).round(0).rename(columns=SHORT)
lines += ["live monthly k @20 MW", lm.to_string(), ""]

px = bk.load_prices(bk.newest_archive(bk.DEFAULT_HISTORY))
ds = px.groupby("delivery_day")["spread"].mean()
reg = ds.shift(2).rolling(14, min_periods=10).mean()  # gate-legal: D-2..D-15 daily means
for fam in ("d", "c"):
    for L in (60, 180):
        D = daily(L, fam)
        D["best"] = D[TEAMS].max(axis=1)
        D["gap"] = D["v2rs"] - D[TEAMS].max(axis=1)
        D["gapMix"] = D["v2rs"] - D["Mixstars"]
        D["ms"] = ds.reindex(D.index)
        D["reg"] = pd.cut(reg.reindex(D.index), [-1e9, -8, -2, 2, 8, 1e9], labels=["<-8", "-8..-2", "-2..2", "2..8", ">8"])
        g = D.groupby("reg", observed=True).agg(n=("gap", "size"), v2rs=("v2rs", "mean"), Mix=("Mixstars", "mean"),
                                               gapMix=("gapMix", "mean"), gapBest=("gap", "mean"))
        lines += [f"fam {fam} @{L}: per-day k by gate-legal regime (mean spread D-2..D-15)", (g / [1, 1e3, 1e3, 1e3, 1e3]).round(2).to_string()]
        M = D.groupby(D.index.str[:7]).agg(ms=("ms", "mean"), gapMix=("gapMix", "sum"))
        lines += [f"corr(month mean spread, month v2rs-Mixstars) = {M.ms.corr(M.gapMix):.2f}", ""]
txt = "\n".join(lines)
(R / "regime.txt").write_text(txt)
print(txt)
