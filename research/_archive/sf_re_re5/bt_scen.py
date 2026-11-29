"""Scenario-conditional overlays on the v2rs book, via research/leaders60/bt.py engine (550 d, gate-legal).
tr<N> = mean of the last N*24 settled hourly spreads before the gate (D-1 12:00). am = day-mean |Ŝ| of the 24 gate Ŝ.
  ag<N>_<f>   q×f when sign(Ŝ)≠sign(trN)                 (half size against the regime)
  ln<N>_<k>   Ŝ+k·trN only when sign(Ŝ)==sign(trN)        (lean with regime when Ŝ agrees)
  lv<N>_<k>   Ŝ+k·trN always                              (plain regime lean, reference)
  lw<N>_<k>   Ŝ+k·trN only on weak days (am < median_am of trailing history = AMTH)
  wk_<f>      q×f on weak days
"""
import importlib.util, sys, json, time
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("lbt", ROOT / "research/leaders60/bt.py"); B = importlib.util.module_from_spec(spec); spec.loader.exec_module(B)
AMTH = float(sys.argv[1]) if len(sys.argv) > 1 else 15.0

def s_adj(name, s, h, L24, mh):
    if name.startswith(("ln", "lv", "lw")):
        N, k = name[2:].split("_"); tr = mh[f"tr{N}"]; k = float(k)
        if not np.isfinite(tr): return s
        if name.startswith("lv"): return s + k * tr
        if name.startswith("ln"): return s + k * tr if np.sign(s) == np.sign(tr) else s
        return s + k * tr if mh["am"] < AMTH else s
    return s

def book(name, s, d, cap, n, mh):
    ob = B.v2rs(s, d, cap, n, -500.0, 4000.0)
    f = 1.0
    if name.startswith("ag"):
        N, ff = name[2:].split("_"); tr = mh[f"tr{N}"]
        if np.isfinite(tr) and np.sign(s) != np.sign(tr): f = float(ff)
    if name.startswith("wk_") and mh["am"] < AMTH: f = float(name[3:])
    if f == 1.0: return ob
    if f == 0: return []
    return [(sd, p, q * f) for (sd, p, q) in ob]

def features(prices, times, rec):
    p = prices[prices["spread"].notna()].sort_values("end_utc")
    gates = prices.groupby("delivery_day")["gate_utc"].first()
    am = rec.assign(a=rec.s_hat.abs(), day=rec.delivery_utc.dt.strftime("%Y-%m-%d")).groupby("day").a.mean()
    F = {}
    end = pd.DatetimeIndex(p["end_utc"]); sp = p["spread"].to_numpy()
    for day, gate in gates.items():
        i = int(end.searchsorted(gate, side="right"))
        F[day] = {"tr10": float(sp[max(0, i-240):i].mean()) if i >= 120 else np.nan,
                  "tr20": float(sp[max(0, i-480):i].mean()) if i >= 240 else np.nan,
                  "am": float(am.get(day, np.nan))}
    nanf = {"tr10": np.nan, "tr20": np.nan, "am": np.nan}
    return {t: (np.nan, F.get(t.strftime("%Y-%m-%d"), nanf)) for t in times}

B.s_adj, B.book = s_adj, book
def job(j): return B.settle(j)
def init(*a): B._init(*a)
if __name__ == "__main__":
    out = ROOT / "research/sf_re_re5/out"; out.mkdir(parents=True, exist_ok=True)
    rec = pd.concat([pd.read_parquet(f) for f in sorted(ROOT.glob("runs/research/sizing/rec_*.parquet"))], ignore_index=True)
    rec = rec.drop_duplicates("delivery_utc").sort_values("delivery_utc", ignore_index=True)
    print("am quantiles", rec.assign(a=rec.s_hat.abs()).groupby(rec.delivery_utc.dt.date).a.mean().quantile([.25,.5,.75]).round(2).to_dict(), flush=True)
    archive = B.bk.newest_archive(B.bk.DEFAULT_HISTORY); prices = B.bk.load_prices(archive)
    curves = B.load_curves(archive); curves = {t: curves[t] for t in rec["delivery_utc"] if t in curves}
    feats = features(prices, rec["delivery_utc"], rec); px = prices.set_index("delivery_utc")
    V = ["base", "ag10_0.5", "ag20_0.5", "ag10_0", "ln10_0.25", "ln10_0.5", "ln20_0.5", "lv10_0.5", "lw10_0.5", "lw10_1", "wk_0.5", "wk_0"]
    from multiprocessing import Pool
    with Pool(8, initializer=init, initargs=(rec, px, curves, feats, 0.0195)) as pool:
        for name, L, d in pool.imap_unordered(job, [(v, 60.0, 10) for v in V]):
            d.to_csv(out / f"{name}_60.csv", index=False); print(json.dumps({"v": name, "all": round(d.pnl.sum())}), flush=True)
