"""v2rs (agg20_0.5, solar ON) on history at 20 MW with the solar180 engine, for scaling live (20 MW) vs history.
Writes out/hist_v2rs_20.parquet. 60/180 come from research/solar180/out/hours_agg20_0.5_on_{60,180}.parquet.

  nice -n 19 .venv/bin/python research/rival_proxy/hist_v2rs20.py
"""
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "research" / "solar180"))
sys.path.insert(0, str(ROOT))
import hist as h  # noqa: E402
from bot import backtest as bk  # noqa: E402
from bot._v1_backtest import load_curves  # noqa: E402

rec = pd.concat([pd.read_parquet(f) for f in sorted((ROOT / "runs/research/sizing/v2rb").glob("rec_*.parquet"))])
rec = rec.drop_duplicates("delivery_utc").sort_values("delivery_utc", ignore_index=True)
adj = pd.concat([pd.read_csv(f) for f in h.OUT.glob("adj_*.csv")])
adj["delivery_utc"] = pd.to_datetime(adj["delivery_utc"], utc=True)
rec = rec.merge(adj.drop_duplicates("delivery_utc")[["delivery_utc", "adj"]], on="delivery_utc", how="inner")
archive = bk.newest_archive(bk.DEFAULT_HISTORY)
prices, curves = bk.load_prices(archive), load_curves(archive)
h._init(rec, prices.set_index("delivery_utc"), curves)
_, _, L, d = h.settle(("agg20_0.5", "on", 20.0))
d.to_parquet(Path(__file__).resolve().parent / "out" / "hist_v2rs_20.parquet")
print(L, round(d["pnl"].sum()), d["day"].nunique())
