"""Curve-shape features per released DA curve day X (2023-24 archive + 2025-05-16..2027-07-30 released JSONs).

Per hour: clearing price cp / volume cq; price move for a +-100 MW and +-500 MW price-taker shift (demand+v / supply+v);
cheap supply depth (supply offered at <=0 EUR and at <=cp-30, as share of cq); supply headroom S(cp+50)-cq;
demand elasticity D(cp-50)-D(cp+50). Day aggregates over hours 06-23 (suffix _d) and 00-23 (suffix _a).
Release timing: curve file for day X carries as_of_simulated_at = X-1 12:00 (it is published with the round that
clears X). So for target day D (gate D-1 12:00) only X <= D-1 is gate-legal; we use X = D-1 and D-2.
Output: /tmp/sell_curves/curvefeat.parquet (one row per curve day X). No API calls.
  .venv/bin/python -I research/sell_curves/feats.py
"""
import glob, json, sys
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path("/home/dev/projects/personal/second-foundation-quant")
sys.path.insert(0, str(ROOT))
from bot.impact import clear  # noqa: E402


def hour_feats(p, S, D):
    cp, cq = clear(p, S, D)
    if not np.isfinite(cp):
        return None
    f = dict(cp=cp, cq=cq)
    for v in (100, 500):
        up = clear(p, S, D + v)[0]; dn = clear(p, S + v, D)[0]
        f[f"up{v}"], f[f"dn{v}"] = up - cp, cp - dn
        f[f"sl{v}"] = 0.5 * ((up - cp) + (cp - dn))
    Sat = lambda x: S[max(0, np.searchsorted(p, x, side="right") - 1)] if x >= p[0] else 0.0
    Dat = lambda x: D[min(len(p) - 1, np.searchsorted(p, x, side="left"))] if x <= p[-1] else 0.0
    f["cheap0"] = Sat(0.0) / cq if cq > 0 else np.nan
    f["cheap30"] = Sat(cp - 30.0) / cq if cq > 0 else np.nan
    f["head50"] = Sat(cp + 50.0) - cq
    f["delast50"] = Dat(cp - 50.0) - Dat(cp + 50.0)
    return f


rows = []
for f in sorted(glob.glob(str(ROOT / "data/history/*/day_ahead_curves/*.parquet"))):
    d = pd.read_parquet(f).sort_values(["delivery_utc", "price_eur_mwh"])
    for t, g in d.groupby("delivery_utc"):
        r = hour_feats(g.price_eur_mwh.to_numpy(float), g.cumulative_supply_mw.to_numpy(float),
                       g.cumulative_demand_mw.to_numpy(float))
        if r:
            rows.append(dict(t=t.tz_convert("UTC"), src="arch", **r))
files = {}
for f in sorted(glob.glob(str(ROOT / "data/orders_decode/curves/curves_*.json"))) + \
        sorted(glob.glob(str(ROOT / "data/sf_shadow/curves/curves_*.json"))):
    files.setdefault(Path(f).stem.split("_")[1], f)
asof_bad = 0
for day, f in sorted(files.items()):
    J = json.loads(Path(f).read_text())
    a = J.get("as_of_simulated_at")
    if a and pd.Timestamp(a).tz_convert("UTC") > pd.Timestamp(day, tz="UTC") - pd.Timedelta(hours=12):
        asof_bad += 1
    for pr in J["products"]:
        r = hour_feats(np.asarray(pr["price_eur_mwh"], float), np.asarray(pr["cumulative_supply_mw"], float),
                       np.asarray(pr["cumulative_demand_mw"], float))
        if r:
            rows.append(dict(t=pd.Timestamp(pr["delivery_start"]).tz_convert("UTC"), src="live", **r))
print("curve days with as_of later than X-1 12:00:", asof_bad, "of", len(files))
H = pd.DataFrame(rows).drop_duplicates("t", keep="last")
H["X"], H["h"] = H.t.dt.strftime("%Y-%m-%d"), H.t.dt.hour
H.to_parquet("/tmp/sell_curves/curvehour.parquet")
cols = [c for c in H.columns if c not in ("t", "src", "X", "h")]
dd = H[H.h >= 6].groupby("X")[cols].mean().add_suffix("_d")
da = H.groupby("X")[cols].mean().add_suffix("_a")
out = dd.join(da)
out["n"] = H.groupby("X").size()
out.to_parquet("/tmp/sell_curves/curvefeat.parquet")
print(out.shape, out.index.min(), out.index.max())
print(out[[c for c in out.columns if c.endswith("_d")]].describe().T.round(2).to_string())
