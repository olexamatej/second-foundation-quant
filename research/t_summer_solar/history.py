"""2023-24 history: standalone pre-registered legs, linear proxy (no book). dav = DA_WEIGHTS blend of archive lead-1 runs."""
import sys
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path("/home/dev/projects/personal/second-foundation-quant"); sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).parent))
from bot import _v2_core as v2
from bot.features import PROVIDERS, DA_WEIGHTS, load_category, forecast_runs_hourly
from reclear import legs

arch = load_category(v2._archive(), "forecasts")
arch = arch[arch.technology == "solar"].copy()
for c in ("create_date_utc", "value_date_utc"):
    arch[c] = pd.to_datetime(arch[c], utc=True)
W = forecast_runs_hourly(arch); W = W[~W.index.duplicated()]
cols = [f"solar_{p}_l1" for p in PROVIDERS]
W[cols] = W[cols].fillna(W[[f"solar_{p}_l9" for p in PROVIDERS]].set_axis(cols, axis=1))  # missing lead-1 -> lead-9
H = pd.read_parquet("/tmp/sfk/hist_hourly.parquet")
H["t"] = pd.to_datetime(H.t, utc=True).dt.as_unit("ns")
H["s"] = H.real - H.da  # column s in this parquet is not the spread
d = pd.DataFrame({"t": H.t, "day": H.t.dt.strftime("%Y-%m-%d"), "h": H.t.dt.hour, "m": H.t.dt.month, "s": H.s.values})
X = W.reindex(pd.DatetimeIndex(H.t))
d["dav"] = sum(w * X[c].values for w, c in zip(DA_WEIGHTS["solar"], cols)) / 1000
d["p1"] = X[cols[0]].values / 1000
print("missing dav share", d.dav.isna().mean().round(4), d.day.min(), d.day.max())
L, summer = legs(d)


def tt(x):
    return x.mean() / x.std() * np.sqrt(len(x))


print(f"{'leg':4s} {'K':>6s} {'period':12s} {'n':>4s} {'k/d':>7s} {'t':>6s} {'ex5':>7s} {'worst':>7s} months+")
for k, q in L.items():
    for K in (0.0195, 0.03):
        p = pd.Series(q * d.s.values - K * q * q).groupby(d.day.values).sum()
        sm = pd.Series(summer).groupby(d.day.values).first()
        for lab, sel in [("summer 2023", sm & p.index.str.startswith("2023")), ("summer 2024", sm & p.index.str.startswith("2024")),
                         ("summer both", sm), ("winter both", ~sm)]:
            x = p[sel]; mo = x.groupby(x.index.str[:7]).mean()
            print(f"{k:4s} {K:6.4f} {lab:12s} {len(x):4d} {x.mean()/1e3:+7.2f} {tt(x):+6.2f} {x.sort_values().iloc[:-5].mean()/1e3:+7.2f} {x.min()/1e3:+7.1f} {(mo>0).sum()}/{len(mo)}")
