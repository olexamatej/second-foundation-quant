"""Map pre-gate forecast vintages and build the hourly revision frame.

  .venv/bin/python -I research/rev_timing/vintages.py > research/rev_timing/out_vintages.txt
-> data/rev_timing/vint.parquet  (index delivery_utc; <tech>_v19/_v03/_v11 DA-blend MW, rev19_<tech>, rev03_<tech> GW)
Disk only (GET cache of the game forecasts feed in ../sf-cleanroom/data/live, sealed holdout not used).
"""
import sys
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path("/home/dev/projects/personal/second-foundation-quant"); sys.path.insert(0, str(ROOT))
from bot.features import DA_WEIGHTS, PROVIDERS
SRC = Path("/home/dev/projects/personal/sf-cleanroom/data/live")
OUT = ROOT / "data/rev_timing"; OUT.mkdir(parents=True, exist_ok=True)

f = pd.read_parquet(SRC / "forecasts.parquet")
f["t"] = f.value_date_utc.dt.floor("h"); f["D"] = f.t.dt.floor("D"); gate = f.D - pd.Timedelta(hours=12)
f["lead"] = ((gate - f.create_date_utc) / pd.Timedelta(hours=1)).round().astype(int)
f["cday"] = (f.D - f.create_date_utc.dt.floor("D")).dt.days
print("runs per (lead, issue hour, issue day offset D-x):")
print(f.groupby(["lead", f.create_date_utc.dt.hour, "cday"]).size().to_string())
assert (f.create_date_utc <= gate).all(), "post-gate run in cache"
print("all rows create_date <= gate: OK; delivery", f.t.min(), "..", f.t.max())
# does any run cover more than its own delivery day?
span = f.groupby("create_date_utc").D.nunique()
print("delivery days per run: max", span.max())

V = {17: "v19", 9: "v03", 1: "v11"}
w = f.groupby(["t", "technology", "forecaster", "lead"]).value_mw.mean().unstack(["technology", "forecaster", "lead"])
out = pd.DataFrame(index=w.index)
for tech, wt in DA_WEIGHTS.items():
    for lead, nm in V.items():
        out[f"{tech}_{nm}"] = sum(wi * w[(tech, p, lead)] for wi, p in zip(wt, PROVIDERS))
    out[f"rev19_{tech}"] = (out[f"{tech}_v11"] - out[f"{tech}_v19"]) / 1000
    out[f"rev03_{tech}"] = (out[f"{tech}_v11"] - out[f"{tech}_v03"]) / 1000
out.index.name = "delivery_utc"

# which vintage is the brief outlook?
r = pd.read_parquet(SRC / "round_hourly.parquet"); r.index = pd.to_datetime(r.delivery_start, utc=True)
print("\nmean |brief outlook - vintage| MW (per provider):")
for tech in ("wind", "load", "solar"):
    for p in PROVIDERS:
        o = r[f"{tech}_{p}"]; x = w[tech][p].reindex(o.index)
        print(f"  {tech:5s} {p}: " + "  ".join(f"{V[l]} {np.nanmean(np.abs(o - x[l])):7.1f}" for l in (17, 9, 1)))

# revision size and midnight-jump decomposition (wind, 4-provider mean as in jz)
wm = {l: w["wind"][list(PROVIDERS)].xs(l, axis=1, level=1).mean(axis=1) for l in (17, 9, 1)}
d00 = out.index[out.index.hour == 0]
prev23 = d00 - pd.Timedelta(hours=1)
ok = prev23.isin(out.index)
d00, prev23 = d00[ok], prev23[ok]
jump = wm[1].loc[d00].values - wm[1].loc[prev23].values                 # v11(D,00) - v11(D-1,23) = jz numerator
rev = wm[1].loc[d00].values - wm[17].loc[d00].values                      # intra-pre-gate revision at D 00
step = wm[17].loc[d00].values - wm[1].loc[prev23].values                  # vintage step D-1 v11 -> D v19
print(f"\nmidnight wind jump decomposition ({len(d00)} days): sd jump {jump.std():.0f}, sd rev(v11-v19 @00) {rev.std():.0f}, "
      f"sd step(v19 D00 - v11 D-1 23) {step.std():.0f}, corr(jump,rev) {np.corrcoef(jump, rev)[0,1]:.2f}, corr(jump,step) {np.corrcoef(jump, step)[0,1]:.2f}")
for tech in ("wind", "load", "solar"):
    print(f"  {tech}: sd rev19 {out[f'rev19_{tech}'].std()*1000:.0f} MW, sd rev03 {out[f'rev03_{tech}'].std()*1000:.0f} MW, "
          f"corr(rev19, rev03) {out[[f'rev19_{tech}', f'rev03_{tech}']].corr().iloc[0,1]:.2f}")
out.to_parquet(OUT / "vint.parquet"); print("wrote", OUT / "vint.parquet", out.shape)
