"""History 550 d gate engine for finalists (as research/sf_r3/arch_eval.py 'on' arm: DA-curve re-clear + realised
self-impact k 0.0195, 60 MW, 10 orders, live ladder strategy_v2rs.ladder (v2rs+H13), base Ŝ = v2rd + drift).
Variants = base + adjustment from grid.candidates(). -> /tmp/sfsl/engine_daily.parquet"""
import sys
from multiprocessing import Pool
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT, ROOT / "research/sizing", ROOT / "research/crowd180", Path(__file__).parent):
    sys.path.insert(0, str(p))
from bot import backtest as bk, strategy_v2rs as rs
from bot._v1_backtest import load_curves
from bot._v2_backtest import clear_book
from cands import P
import grid

KREAL, CAP, N = 0.0195, 60.0, 10
rec = pd.concat([pd.read_parquet(f) for f in sorted(ROOT.glob("runs/research/sizing/rec_*.parquet"))]).drop_duplicates("delivery_utc").set_index("delivery_utc")
archive = bk.newest_archive(bk.DEFAULT_HISTORY); px = bk.load_prices(archive).set_index("delivery_utc")
ix = P.index[P.src == "hist"].intersection(rec.index)
DL = (rec.d_hat + rec["shift"]).reindex(ix)
NAMES = sys.argv[1:]
C = grid.candidates()
S = {"base": P.base.reindex(ix)}
for n in NAMES:
    S[n] = (P.base + C[n]).reindex(ix)
curves = load_curves(archive); curves = {t: curves[t] for t in ix if t in curves}

def run(name):
    out = {}
    for t in ix:
        cv = curves.get(t)
        if cv is None or not np.isfinite(px.at[t, "realised"]):
            continue
        ob = rs.ladder(float(S[name][t]), float(DL[t]), CAP, N, -500.0, 4000.0)
        if not ob:
            out[t] = 0.0; continue
        base, p, fills = clear_book(*cv, ob)
        net = sum(f if sd == "buy" else -f for (sd, _, _), f in zip(ob, fills))
        out[t] = net * (px.at[t, "realised"] - KREAL * net - (px.at[t, "da"] + (p - base)))
    s = pd.Series(out); return name, s.groupby(s.index.floor("D")).sum()

if __name__ == "__main__":
    with Pool(7) as pool:
        R = dict(pool.map(run, list(S)))
    E = pd.DataFrame(R); E.to_parquet("/tmp/sfsl/engine_daily.parquet")
    print("days", len(E), "base total k", round(E.base.sum() / 1e3, 1))
    for n in NAMES:
        d = E[n] - E.base; t = d.mean() / d.std() * np.sqrt(len(d))
        print(f"{n}: Δ {d.sum()/1e3:+.0f}k t {t:.2f} ex5 {d.sort_values().iloc[:-5].sum()/1e3:+.0f}k | 23H2 {d[:'2023-12-31'].sum()/1e3:+.0f} 24H1 {d['2024-01-01':'2024-06-30'].sum()/1e3:+.0f} 24H2 {d['2024-07-01':].sum()/1e3:+.0f}")
