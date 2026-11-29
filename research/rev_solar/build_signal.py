"""Solar run-revision signal per delivery day (pre-registered in README). -> data/rev_solar/signal.parquet (hourly)
Sources: archive runs (data/history/*/forecasts, 2023-24) and gate-filtered live runs (data/live_forecasts, 2025-01..2026-10-17).
Hourly columns: rev_<src>_l9 / rev_<src>_l17 (CF units), w (clear-sky weight, day max 1), inst, and day-level z_<variant>."""
import glob, json, sys
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path("/home/dev/projects/personal/second-foundation-quant"); sys.path.insert(0, str(ROOT))
from bot import _v2_core as v2
from bot import solar_geometry as sg
from bot.features import PROVIDERS, DA_WEIGHTS, load_category, forecast_runs_hourly
OUT = ROOT / "data/rev_solar"; OUT.mkdir(parents=True, exist_ok=True)

arch = load_category(v2._archive(), "forecasts")
arch = arch[arch.technology == "solar"]
rows = []
for f in sorted(glob.glob(str(ROOT / "data/live_forecasts/20*.json"))):
    for r in json.load(open(f))["forecasts"]:
        if r["technology"] == "solar":
            rows.append(r)
live = pd.DataFrame(rows)
for c in ("create_date_utc", "value_date_utc"):
    live[c] = pd.to_datetime(live[c], utc=True)
arch = arch[live.columns].copy()
for c in ("create_date_utc", "value_date_utc"):
    arch[c] = pd.to_datetime(arch[c], utc=True).astype("datetime64[ns, UTC]"); live[c] = live[c].astype("datetime64[ns, UTC]")
# Amendment 2: cleanroom GET cache of the same feed for delivery after the data/live_forecasts end
cr = pd.read_parquet("/home/dev/projects/personal/sf-cleanroom/data/live/forecasts.parquet")
cr = cr[cr.technology == "solar"].copy()
for c in ("create_date_utc", "value_date_utc"):
    cr[c] = cr[c].astype("datetime64[ns, UTC]")
cr = cr[cr.value_date_utc.dt.floor("D") > live.value_date_utc.max().floor("D")][live.columns]
assert (cr.create_date_utc <= cr.value_date_utc.dt.floor("D") - pd.Timedelta(hours=12)).all(), "post-gate run"
print("cleanroom rows appended", len(cr), cr.value_date_utc.min(), cr.value_date_utc.max())
fc = pd.concat([arch, live, cr], ignore_index=True)
W = forecast_runs_hourly(fc)
W = W[~W.index.duplicated()]

# installed MW + realised: archive hourly history; live from audit frame caches (rd_* via reclear.frame)
H = v2.history_frame()[["solar_mw", "solar_installed_mw"]]
spec = __import__("importlib.util").util.spec_from_file_location("rc", ROOT / "research/rhat_mm_verify/reclear.py")
rc = __import__("importlib.util").util.module_from_spec(spec); spec.loader.exec_module(rc)
fr = rc.frame().set_index("delivery_utc")
inst = pd.concat([H.solar_installed_mw, fr.solar_installed_mw]).groupby(level=0).last()
real = H.solar_mw
W = W.join(inst.rename("inst"), how="left")
W["inst"] = W.inst.ffill()

geo = sg.fit_geometry(sg.GEOMETRY_TRAIN_END)
site, gain, power = geo
sun = sg.projected_sun(sg.solar_minutes(W.index, sg.SUBHOUR_MINUTES), site)
env = np.minimum(1.0, gain * np.mean(np.clip(sun, 0, None) ** power, axis=1))
hr = W.index.hour
env = np.where((hr >= 6) & (hr <= 18), env, 0.0)
W["w_raw"] = env
day = W.index.floor("D")
W["w"] = W.w_raw / W.groupby(day).w_raw.transform("max").replace(0, np.nan)

for lead in (9, 17):
    R = np.column_stack([(W[f"solar_{p}_l1"] - W[f"solar_{p}_l{lead}"]) / W.inst for p in PROVIDERS])
    for i, p in enumerate(PROVIDERS):
        W[f"rev_{p}_l{lead}"] = R[:, i]
    W[f"rev_mean_l{lead}"] = np.nanmean(R, axis=1)
    W[f"rev_da_l{lead}"] = R @ np.asarray(DA_WEIGHTS["solar"])

# best provider: lowest archive daylight MAE of lead-1 run vs realised
A = W[W.index < "2025-01-01"].join(real.rename("real"))
dl = A.w > 0
mae = {p: float((A.loc[dl, f"solar_{p}_l1"] - A.loc[dl, "real"]).abs().mean()) for p in PROVIDERS}
best = min(mae, key=mae.get)
print("archive daylight MAE (MW):", {k: round(v) for k, v in mae.items()}, "best =", best)
W["rev_best_l9"] = W[f"rev_{best}_l9"]

def dayz(col):
    num = (W.w * W[col]).groupby(day).sum(min_count=1); den = W.w.groupby(day).sum()
    X = num / den
    sd = X[X.index < "2025-01-01"].std()
    return X, sd
Z = {}
for name, col in (("mean", "rev_mean_l9"), ("best", "rev_best_l9"), ("da", "rev_da_l9"), ("l17", "rev_mean_l17")):
    X, sd = dayz(col); Z[name] = (X / sd).clip(-4, 4); print(f"z_{name}: archive sd(X) {sd:.5f} CF, n days {X.notna().sum()}")
Zd = pd.DataFrame(Z); Zd.index.name = "day"
Zd.to_parquet(OUT / "zday.parquet")
keep = ["inst", "w"] + [c for c in W.columns if c.startswith("rev_")]
W[keep].to_parquet(OUT / "signal.parquet")
json.dump({"best": best, "mae": mae, "geometry": [list(site), gain, power]}, open(OUT / "meta.json", "w"))
print(Zd.describe().round(2)); print("live range", Zd[Zd.index >= "2025-01-01"].dropna().index.min(), Zd.dropna().index.max())
