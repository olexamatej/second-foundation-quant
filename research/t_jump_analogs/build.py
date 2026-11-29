"""Build one hourly panel R2+R3 (2025-07-31..2028-02-14) with all gate-known forecasters, realised values, spread, our net.
Sources: data/live180_incr/*.csv (R2 + R3 to 2027-05-08), /tmp/tja/r3_2027-0[5-8]*.csv + r3_2028-02.csv (krejzac mirror),
/tmp/sfk/r3b.csv (2027-09..2028-02-03). Output /tmp/tja/panel.parquet."""
import glob, json
import numpy as np, pandas as pd

ROOT = "/home/dev/projects/personal/second-foundation-quant"
files = sorted(glob.glob(f"{ROOT}/data/live180_incr/*.csv")) + sorted(glob.glob("/tmp/tja/r3_20*.csv")) + ["/tmp/sfk/r3b.csv"]
d = pd.concat([pd.read_csv(f) for f in files], ignore_index=True)
d["t"] = pd.to_datetime(d.delivery_utc, utc=True)
d = d.sort_values(["t", "first_seen_utc"]).drop_duplicates("t", keep="last")


def arr(c):
    return np.array([json.loads(x) if isinstance(x, str) else [np.nan] * 4 for x in d[c]], float)


out = pd.DataFrame({"t": d.t.values, "day": d.t.dt.strftime("%Y-%m-%d").values, "h": d.t.dt.hour.values,
                    "cap": d["capacity_phase_mw"].values, "da": d["market.day_ahead_price_eur_mwh"].values,
                    "y": d["market.spread_eur_mwh"].values, "net": d["team.net_energy_mwh"].values,
                    "pnl": d["team.pnl_eur"].values})
for q in ("wind", "solar", "load"):
    a = arr(f"forecasts.{q}.forecasters_mw")
    for i in range(4):
        out[f"{q}{i}"] = a[:, i]
    out[f"{q}_da"] = d[f"forecasts.{q}.da_view_mw"].values
    out[f"{q}_real"] = d[f"forecasts.{q}.realised_mw"].values
    out[f"{q}_spm"] = d[f"forecasts.{q}.spread_per_mw_eur"].values
out["th_ann"] = d["forecasts.thermal.announced_mw"].values
out["th_av"] = d["forecasts.thermal.available_mw"].values
out.to_parquet("/tmp/tja/panel.parquet")
print(out.shape, out.day.min(), out.day.max(), "days", out.day.nunique())
print(out.groupby(out.day.str[:7]).agg(n=("y", "size"), y=("y", lambda v: v.notna().mean()), net=("net", lambda v: v.notna().mean()),
                                       load=("load0", lambda v: v.notna().mean()), th=("th_ann", lambda v: v.notna().mean())).to_string())
