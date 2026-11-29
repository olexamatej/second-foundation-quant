"""History 550 d gate engine (= research/sf_search_level/engine.py: DA-curve re-clear, realised self-impact 0.0195,
60 MW, 10 orders, live ladder strategy_v2rs.ladder v2rs+H13, base Ŝ = recorded v2rd + v2rb drift from /tmp/sfsl/panel).
Variants: Ŝ + dS and cap = 60·m from wfeat.py. Night is traded (history engine convention; base = 8259.2k).
-> /tmp/sf_wind_gap_engine.parquet"""
import sys
from multiprocessing import Pool
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from bot import backtest as bk, strategy_v2rs as rs
from bot._v1_backtest import load_curves
from bot._v2_backtest import clear_book

KREAL, CAP, N = 0.0195, 60.0, 10
V = ["W1", "W2", "W3", "W4", "W5"]
rec = pd.concat([pd.read_parquet(f) for f in sorted(ROOT.glob("runs/research/sizing/rec_*.parquet"))]).drop_duplicates("delivery_utc").set_index("delivery_utc")
archive = bk.newest_archive(bk.DEFAULT_HISTORY); px = bk.load_prices(archive).set_index("delivery_utc")
P = pd.read_parquet("/tmp/sfsl/panel.parquet")
ix = P.index[P.src == "hist"].intersection(rec.index)
DL = (rec.d_hat + rec["shift"]).reindex(ix)
WF = pd.read_parquet("/tmp/sf_wind_gap_wf.parquet"); WF = WF[WF.src == "hist"].reindex(ix)
for v in V:  # hours without gate wind features keep the base book
    WF[f"{v}_dS"] = WF[f"{v}_dS"].fillna(0.0); WF[f"{v}_m"] = WF[f"{v}_m"].fillna(1.0)
base = P.base.reindex(ix)
curves = load_curves(archive); curves = {t: curves[t] for t in ix if t in curves}


def run(name):
    S = base if name == "base" else base + WF[f"{name}_dS"]
    M = pd.Series(1.0, index=ix) if name == "base" else WF[f"{name}_m"]
    out = {}
    for t in ix:
        cv = curves.get(t)
        if cv is None or not np.isfinite(px.at[t, "realised"]):
            continue
        ob = rs.ladder(float(S[t]), float(DL[t]), CAP * float(M[t]), N, -500.0, 4000.0)
        if not ob:
            out[t] = 0.0; continue
        b0, p, fills = clear_book(*cv, ob)
        net = sum(f if sd == "buy" else -f for (sd, _, _), f in zip(ob, fills))
        out[t] = net * (px.at[t, "realised"] - KREAL * net - (px.at[t, "da"] + (p - b0)))
    s = pd.Series(out); return name, s.groupby(s.index.floor("D")).sum()


if __name__ == "__main__":
    with Pool(6) as pool:
        R = dict(pool.map(run, ["base"] + V))
    E = pd.DataFrame(R); E.to_parquet("/tmp/sf_wind_gap_engine.parquet")
    print("days", len(E), "base total k", round(E.base.sum() / 1e3, 1), "(expect 8259.2)")
    for n in V:
        d = E[n] - E.base; t = d.mean() / d.std() * np.sqrt(len(d))
        print(f"{n}: Δ {d.sum()/1e3:+.0f}k t {t:+.2f} ex5 {d.sort_values().iloc[:-5].sum()/1e3:+.0f}k | 23H2 {d[:'2023-12-31'].sum()/1e3:+.0f} "
              f"24H1 {d['2024-01-01':'2024-06-30'].sum()/1e3:+.0f} 24H2 {d['2024-07-01':].sum()/1e3:+.0f}")
