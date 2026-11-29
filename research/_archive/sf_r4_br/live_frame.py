"""Build hourly live frame 2025-01..: outlook + realised fundamentals + market (from /tmp/sfrefit round data) and
history 2023-24 gate frame subset with same columns. Output out/frame.parquet (git-ignored)."""
import glob, json, sys
from pathlib import Path
import pandas as pd
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT))
from bot.features import da_blend
O, R, M = {}, {}, {}
for f in sorted(glob.glob("/tmp/sfrefit/rd_*.json")):
    r = json.load(open(f))
    for o in r["outlook"]: O[o["delivery_start"]] = o
    for o in r["realised_fundamentals"]:
        if o.get("realised_available"): R[o["delivery_start"]] = o
    for o in r["market"]:
        if o.get("realised_available"): M[o["delivery_start"]] = o
def df(d): 
    x = pd.DataFrame(list(d.values())); x["delivery_utc"] = pd.to_datetime(x.delivery_start, utc=True); return x.drop(columns=[c for c in ["delivery_start", "delivery_end", "realised_available"] if c in x]).set_index("delivery_utc")
live = df(O).drop(columns=["delivery_utc"], errors="ignore").join(df(R), how="left").join(df(M), how="left")
live = live.rename(columns={"settlement_price_eur_mwh": "realised_price_eur_mwh"})
live["src"] = "live"
from bot import _v2_core as core
h = core.history_frame()
cols = [c for c in live.columns if c in h.columns]
hist = h[cols].copy(); hist["src"] = "hist"
fr = pd.concat([hist, live[cols + ["src"]]]).sort_index()
fr = fr[~fr.index.duplicated(keep="last")]
fr = fr.join(da_blend(fr))
Path("out").mkdir(exist_ok=True); fr.to_parquet("out/frame.parquet")
print(fr.shape, fr.index.min(), fr.index.max()); print(fr.columns.tolist())
print("missing in live cols:", set(live.columns) - set(cols))
