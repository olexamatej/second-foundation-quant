"""PREREG official check 1: official round 2 brief outlook (snapshot behind 20261129T022850Z_dev_r2_team_receipts_5466d5,
copied read-only from the VM to /tmp/sfwind180/r2off/full-official) vs the rebuilt gate brief (sf60_refit2/livedata) the arm used.
  parity_official.py > out_parity_official.txt"""
import gzip, json, sys
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "research/sf60_refit2"), str(ROOT / "research/sf_shadow")]
import livedata as ld  # noqa: E402

COLS = [f"{k}_forecaster_{i}" for k in ("wind", "solar", "load") for i in range(1, 5)] + \
       ["wind_installed_mw", "solar_installed_mw", "thermal_announced_mw"]
mx, ndiff, nd, miss, mkd = {c: 0.0 for c in COLS}, 0, 0, 0, 0.0
_, mk, _ = ld.round_data()
for f in sorted(Path("/tmp/sfwind180/r2off/full-official").glob("2*.json.gz")):
    d = json.loads(gzip.decompress(f.read_bytes()))
    day = pd.Timestamp(d["brief"]["delivery_day"], tz="UTC")
    if day > pd.Timestamp("2026-08-17", tz="UTC"):
        continue
    o = pd.DataFrame(d["brief"]["outlook"]).set_index("delivery_utc")
    o.index = pd.to_datetime(o.index, utc=True)
    b = ld.brief(day)
    if len(b.get("outlook", [])) != 24:
        miss += 1; continue
    r = pd.DataFrame(b["outlook"]); r.index = pd.to_datetime(r.delivery_utc, utc=True)
    nd += 1; dd = False
    for c in COLS:
        if c in r:
            x = float(np.nanmax(np.abs(o[c].astype(float) - r[c].reindex(o.index).astype(float))))
            mx[c] = max(mx[c], x); dd |= x > 1e-6
    ndiff += dd
    for m in d["market"]:
        t = pd.Timestamp(m["delivery_start"]).tz_convert("UTC")
        if t in mk:
            mkd = max(mkd, abs(m["settlement_price_eur_mwh"] - mk[t]["settlement_price_eur_mwh"]),
                      abs(m["day_ahead_price_eur_mwh"] - mk[t]["day_ahead_price_eur_mwh"]))
print(f"official days compared {nd} (missing rebuilt brief {miss}); days with any outlook |Δ| > 1e-6: {ndiff}")
print("max |Δ| per column:", {c: round(v, 6) for c, v in mx.items()})
print(f"max |Δ| DA / settlement price official vs rebuilt: {mkd:.2e}")
