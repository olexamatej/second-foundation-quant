"""Gate-engine (research/leaders60/bt.py machinery, 550 d) for slow-level / sign / constant / hour-block tilts of Ŝ.
  ew<hl>_<k>   Ŝ + k·clip(EWMA_hl(daily mean spread, days ≤ D−2), ±30)
  es<hl>_<x>   Ŝ + x·sign(EWMA_hl)
  et<hl>_<x>   Ŝ + x·sign(EWMA_hl) if |EWMA_hl| > 5 else Ŝ
  hb<hl>_<x>   Ŝ + x·HB[h]·sign(EWMA_hl of daily (mean 06–16 − mean 20–23))
  cst<x>       Ŝ + x (constant, 'manual regime call')
Usage: nice -n19 .venv/bin/python -I research/sf_re_re3/tilt_bt.py
"""
import json, sys, time
from multiprocessing import Pool
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]
import importlib.util
_sp = importlib.util.spec_from_file_location("lbt", ROOT / "research/leaders60/bt.py")
L = importlib.util.module_from_spec(_sp); sys.modules["lbt"] = L; _sp.loader.exec_module(L)
HB = L.HB

def level_feats(prices, times):
    p = prices[prices["spread"].notna()].copy()
    p["day"] = p["delivery_utc"].dt.floor("D"); p["h"] = p["delivery_utc"].dt.hour
    g = p.groupby("day")
    dm = g.spread.mean()[g.size() >= 20]
    blk = (p[p.h.between(6, 16)].groupby("day").spread.mean() - p[p.h >= 20].groupby("day").spread.mean()).reindex(dm.index)
    F = {}
    for day in sorted(set(t.floor("D") for t in times)):
        r = dm[dm.index <= day - pd.Timedelta(days=2)].iloc[-240:]
        b = blk[blk.index <= day - pd.Timedelta(days=2)].iloc[-240:]
        f = {}
        if len(r) >= 10:
            age = ((day - r.index) / pd.Timedelta(days=1)).to_numpy(float)
            for hl in (10, 20, 30, 45, 60, 90):
                w = 0.5 ** (age / hl)
                f[("lv", hl)] = float(np.sum(w * r.to_numpy()) / w.sum())
                bv = b.to_numpy(); m = np.isfinite(bv)
                f[("hb", hl)] = float(np.sum(w[m] * bv[m]) / w[m].sum())
        F[day] = f
    return F

def s_adj(name, s, h, f, mh):
    if name == "base": return s
    if name.startswith("cst"): return s + float(name[3:])
    kind = name[:2]; hl, x = name[2:].split("_"); hl = int(hl); x = float(x)
    if kind == "hb":
        v = f.get(("hb", hl)); return s if v is None else s + x * HB[h] * np.sign(v)
    v = f.get(("lv", hl))
    if v is None: return s
    if kind == "ew": return s + x * float(np.clip(v, -30, 30))
    if kind == "es": return s + x * np.sign(v)
    if kind == "et": return s + (x * np.sign(v) if abs(v) > 5 else 0.0)
    raise ValueError(name)

VARIANTS = ["base"] + [f"ew{h}_{k}" for h in (20, 45, 90) for k in (0.25, 0.5)] + \
           [f"es{h}_{x}" for h in (20, 45, 90) for x in (3, 6)] + [f"et{h}_6" for h in (20, 45)] + \
           [f"hb{h}_{x}" for h in (10, 30, 60) for x in (3, 6)] + ["cst3", "cst-3", "cst6"]

def main():
    import glob
    rec = pd.concat([pd.read_parquet(f) for f in sorted(ROOT.glob("runs/research/sizing/rec_*.parquet"))], ignore_index=True)
    rec = rec.drop_duplicates("delivery_utc").sort_values("delivery_utc", ignore_index=True)
    archive = L.bk.newest_archive(L.bk.DEFAULT_HISTORY)
    prices = L.bk.load_prices(archive)
    curves = L.load_curves(archive)
    curves = {t: curves[t] for t in rec["delivery_utc"] if t in curves}
    lf = level_feats(prices, rec["delivery_utc"])
    base = L.features(prices, rec["delivery_utc"])
    feats = {t: (lf.get(t.floor("D"), {}), base[t][1]) for t in rec["delivery_utc"]}
    L.s_adj = s_adj  # patch; forked workers inherit
    px = prices.set_index("delivery_utc")
    out = ROOT / "research/sf_re_re3/bt"; out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    with Pool(6, initializer=L._init, initargs=(rec, px, curves, feats, 0.0195)) as pool:
        for name, lim, d in pool.imap_unordered(L.settle, [(v, 60.0, 10) for v in VARIANTS]):
            d.to_csv(out / f"{name}.csv", index=False)
            print(json.dumps({"variant": name, "days": len(d), "all": round(d.pnl.sum()), "secs": round(time.time() - t0)}), flush=True)

if __name__ == "__main__":
    main()
