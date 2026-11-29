"""Hourly panel 2023-01..latest with gate-legal forecaster features + krejzac team/day table.

fd_h = sum_tech c_tech * (equal-weight provider mean - DA-blend view), EUR/MWh. This is exactly -diagnostic_nowcast
(checked: corr -1.000, slope -1.000 on r3), i.e. Els' "dev nowcast fade" and Meow's "fd" are the same signal.
Forecasts are the gate (D-1 12:00) provider runs: archive outlook (gate_utc column), rd frame outlook, CSV forecasters_mw
(r2 CSVs static from /tmp/sf_r3x/data; r3 from data/mirror/r3.csv = krejzac mirror CSV, delivery to 2027-12-11).
y and our realised net q_us: archive (q=0, no teams), krejzac hours 2025-01-01.. (our_net_mwh), CSV team.net_energy_mwh.

  .venv/bin/python -I research/sell_leaders/build.py
Out: data/sell_leaders/hourly.parquet, days.parquet (gitignored data dir)
"""
import glob, json, sys
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from bot.features import DA_WEIGHTS, PROVIDERS, SPREAD_PER_MW  # noqa: E402

OUT = ROOT / "data/sell_leaders"; OUT.mkdir(parents=True, exist_ok=True)
TECH = ("wind", "solar", "load")
H = ROOT / "data/history/bf318d540b5eada3e4afe38afe0c48655caa0b6ba33acfc8f43970ff12353c3f"


def feats(df):
    """df has {tech}_{provider} columns -> fd, per-tech means, DA views."""
    o = pd.DataFrame(index=df.index)
    fd = 0.0
    for t in TECH:
        P = np.column_stack([df[f"{t}_{p}"].to_numpy(float) for p in PROVIDERS])
        o[f"{t}_mean"] = P.mean(1)
        o[f"{t}_view"] = P @ np.array(DA_WEIGHTS[t])
        o[f"{t}_fd"] = SPREAD_PER_MW[t] * (o[f"{t}_mean"] - o[f"{t}_view"])
        fd = fd + o[f"{t}_fd"]
    o["fd"] = fd
    return o


# 1. archive 2023-24 (gate forecasts + settled spread)
A = pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(str(H / "prices_hourly/*.parquet")))])
A = A.rename(columns={f"{t}_forecaster_{i}": f"{t}_forecaster_{i}" for t in TECH for i in range(1, 5)})
arch = pd.concat([pd.DataFrame({"t": pd.to_datetime(A.delivery_utc, utc=True), "y": A.spread_eur_mwh.values,
                                "q": 0.0}).reset_index(drop=True), feats(A).reset_index(drop=True)], axis=1)
arch["src"] = "arch"

# 2. rd frame outlook 2025-01..2027-07 (gate outlook)
out = {}
for f in sorted(glob.glob("/tmp/sfrefit/rd_*.json")):
    for r in json.load(open(f)).get("outlook") or []:
        out[pd.Timestamp(r["delivery_start"]).tz_convert("UTC")] = r
O = pd.DataFrame(list(out.values())); O["t"] = list(out.keys())
rd = pd.concat([O[["t"]].reset_index(drop=True), feats(O).reset_index(drop=True)], axis=1); rd["src"] = "rd"

# 3. CSVs r2 + r3 (gate forecasts incl. unsettled future days)
cols = ["delivery_utc"] + [f"forecasts.{t}.forecasters_mw" for t in TECH]
C = pd.concat([pd.read_csv(f, low_memory=False, usecols=cols) for f in
               sorted(glob.glob("/tmp/sf_r3x/data/r2_*.csv")) + [str(ROOT / "data/mirror/r3.csv")]])
for t in TECH:
    P = np.array([json.loads(v) if isinstance(v, str) else [np.nan] * 4 for v in C[f"forecasts.{t}.forecasters_mw"]])
    for i, p in enumerate(PROVIDERS):
        C[f"{t}_{p}"] = P[:, i]
C["t"] = pd.to_datetime(C.delivery_utc, utc=True)
csv = pd.concat([C[["t"]].reset_index(drop=True), feats(C).reset_index(drop=True)], axis=1); csv["src"] = "csv"
fc = pd.concat([rd, csv]).dropna(subset=["fd"]).drop_duplicates("t", keep="last")  # CSV overrides rd

# 4. krejzac hours (y, our net) + team/day table
hrs, tm = [], []
for f in sorted(glob.glob(str(ROOT / "data/krejzac/days/*.json"))):
    d = json.load(open(f))
    if not d.get("complete"):
        continue
    for x in d["hours"]:
        hrs.append((pd.Timestamp(x["delivery_utc"]), x["spread_eur_mwh"], x.get("our_net_mwh"), x.get("dominant_driver")))
    for t in d["teams"]:
        tm.append(dict(day=d["day"], cap=d.get("cap_mw"), regime=d.get("regime"), team=t["team_name"], pnl=t["pnl_eur"],
                       imp=t.get("implied_avg_mw"), us=bool(t.get("is_us"))))
K = pd.DataFrame(hrs, columns=["t", "y", "q", "drv"]); K["q"] = K.q.fillna(0.0)
live = K.merge(fc, on="t", how="left")
h = pd.concat([arch, live]).drop_duplicates("t", keep="last").sort_values("t").reset_index(drop=True)
h["day"] = h.t.dt.strftime("%Y-%m-%d"); h["h"] = h.t.dt.hour
h["era"] = np.select([h.day < "2025-01-01", h.day < "2025-07-31", h.day < "2026-11-23"], ["arch", "r1", "r2"], "r3")
h.to_parquet(OUT / "hourly.parquet")
T = pd.DataFrame(tm); T.to_parquet(OUT / "days.parquet")
Td = T.drop_duplicates("day"); (OUT / "regime_by_day.json").write_text(json.dumps(dict(zip(Td.day, Td.regime))))
print(h.groupby("era").agg(d0=("day", "min"), d1=("day", "max"), n=("day", "nunique"), fd_na=("fd", lambda s: s.isna().mean())))
print("fd last day with forecasts:", h.dropna(subset=["fd"]).day.max(), "| krejzac teams", T.day.min(), "..", T.day.max())
