"""Is cheap0_{D-1} just a proxy for gate-known renewables? y_D ~ shm + cheap0_z(D-1) + ren share forecasts of D and D-1
(+ thermal announced share). Hist: archive forecasters; live: base.parquet DA-weighted forecasts.
  .venv/bin/python -I research/sell_curves/control.py > research/sell_curves/out_control.txt
"""
import glob, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, pandas as pd
from common import ROOT, TMP

D = pd.read_parquet(TMP / "days.parquet")
fs = sorted(glob.glob(str(ROOT / "data/history/*/prices_hourly/*.parquet")))
a = pd.concat([pd.read_parquet(f) for f in fs])
a["t"] = pd.to_datetime(a.delivery_utc, utc=True)
f = lambda g: a[[f"{g}_forecaster_{i}" for i in range(1, 5)]].mean(axis=1).to_numpy()
A = pd.DataFrame({"t": a.t.to_numpy(), "w": f("wind"), "s": f("solar"), "l": f("load"), "th": a.thermal_announced_mw.to_numpy()})
b = pd.read_parquet(TMP / "base.parquet")
B = pd.DataFrame({"t": b.t, "w": b.wind_da, "s": b.solar_da, "l": b.load_da, "th": b.th_ann})
H = pd.concat([A, B], ignore_index=True); H["t"] = pd.to_datetime(H.t, utc=True); H = H.drop_duplicates("t", keep="last")
H = H[H.t.dt.hour >= 6]
H["day"] = H.t.dt.floor("D").dt.tz_localize(None)
G = H.groupby("day").agg(w=("w", "mean"), s=("s", "mean"), l=("l", "mean"), th=("th", "mean"))
G["ren"] = (G.w + G.s) / G.l; G["wsh"] = G.w / G.l; G["ssh"] = G.s / G.l; G["thm"] = G.th / G.l
D.index = pd.to_datetime(D.index).tz_localize(None) if D.index.tz is not None else pd.to_datetime(D.index)
for c in ("ren", "wsh", "ssh", "thm"):
    D[c + "_D"] = G[c].reindex(D.index).values
    D[c + "_D1"] = G[c].reindex(D.index - pd.Timedelta(days=1)).values


def fit(x, cols):
    x = x.dropna(subset=["y"] + cols)
    X = np.c_[np.ones(len(x)), (x[cols] - x[cols].mean()) / x[cols].std()]
    bb, *_ = np.linalg.lstsq(X, x.y.values, rcond=None)
    e = x.y.values - X @ bb; V = e @ e / (len(x) - X.shape[1]) * np.linalg.inv(X.T @ X)
    return len(x), {c: (bb[i + 1], bb[i + 1] / np.sqrt(V[i + 1, i + 1])) for i, c in enumerate(cols)}


ERAS = [("hist 23-07..24", (D.era == "hist") & D.hasS), ("r2 (from 07-31)", (D.era == "r2")), ("r3", D.era == "r3"),
        ("r3 04-05..06-30", (D.index >= "2027-04-05") & (D.index < "2027-07-01")), ("r3 07-01..", D.index >= "2027-07-01")]
SPECS = [["shm", "cheap0_d_z_l1"], ["shm", "ren_D", "ren_D1"], ["shm", "cheap0_d_z_l1", "ren_D", "ren_D1"],
         ["shm", "cheap0_d_z_l1", "wsh_D", "ssh_D", "wsh_D1", "ssh_D1", "thm_D"]]
for nm, sel in ERAS:
    print(f"== {nm}")
    for sp in SPECS:
        n, r = fit(D[sel], sp)
        print(f"  n{n:4d} " + "  ".join(f"{c} {v[0]:+5.1f} (t{v[1]:+5.1f})" for c, v in r.items()))
print("\ncorr(cheap0_d_l1, ren_D1) by era:", {nm: round(D[sel].cheap0_d_l1.corr(D[sel].ren_D1), 2) for nm, sel in ERAS})
