"""Archive (2023-07..2024-12) walk-forward Ŝ_v2r split into Ŝ_v2 and the lag-1 overlay, per gate, exactly as
research/sizing/record.py calls strategy_v2r.predict (gate-masked known spreads). -> /tmp/sfrefit2/r3_arch_<i>.parquet
Usage: arch_rec.py START END TAG   (chunks run in parallel; WARM not needed: no drift store here, eval rebuilds it)"""
import sys, time
from pathlib import Path
import json
import pandas as pd
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT))
from bot import backtest as bk, strategy_v2r

archive = bk.newest_archive(bk.DEFAULT_HISTORY)
tz = json.loads((archive / "manifest.json").read_text()).get("market_tz", "UTC")
prices = bk.load_prices(archive)
start, end, tag = pd.Timestamp(sys.argv[1], tz="UTC"), pd.Timestamp(sys.argv[2], tz="UTC"), sys.argv[3]
rows, t0 = [], time.time()
for day_str, day in prices.groupby("delivery_day", sort=True):
    t_first = day["delivery_utc"].iloc[0]
    if not start <= t_first < end or day["realised"].isna().all():
        continue
    gate = day["gate_utc"].iloc[0]
    known = prices[(prices["end_utc"] <= gate) & prices["spread"].notna()][["delivery_utc", "spread", "da"]].reset_index(drop=True)
    p = strategy_v2r.predict(bk.make_brief(day, tz, 60.0, -500.0, 4000.0, 10), known)
    if p is None:
        continue
    rows.append(pd.DataFrame({"delivery_utc": pd.to_datetime(p.delivery_utc, utc=True), "day": day_str, "on": p.s_hat.to_numpy(float),
                              "off": p.s_v2.to_numpy(float), "d_hat": p.d_hat.to_numpy(float)}))
out = pd.concat(rows, ignore_index=True)
out.to_parquet(f"/tmp/sfrefit2/r3_arch_{tag}.parquet")
print(tag, out.day.nunique(), "days", round(time.time() - t0), "s")
