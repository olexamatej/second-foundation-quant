"""550-day gate-engine history (2023-07..2024-12) for lag1 ON/OFF x wind_anom k, H13 ladder (bot/strategy_v2rs.ladder),
60 MW, 10 orders, DA-curve re-clear + realised self-impact k 0.0195 (research/leaders60/bt.py engine, as sf_r3/arch_eval).
Walk-forward Ŝ_v2r / Ŝ_v2 split per gate from sf_r3/arch_rec.py (strategy_v2r.predict, gate-masked spreads, as
research/sizing/record.py). Drift shift (K .5, hl 10, min 5, cap 15) on each arm's OWN Ŝ history (VM nolag1 = lag-free store).
wind_anom term = k * wind_anom / sd_hist (data/live_forecasts/hist_feat.parquet, gate-legal forecasts). 'rec' reproduces 7.89M.
-> out/hist_daily.parquet"""
import sys
from multiprocessing import Pool
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT, ROOT / "research/sizing", ROOT / "research/crowd180"):
    sys.path.insert(0, str(p))
from bot import backtest as bk, _v2rb_core as cb, strategy_v2rs as rs
from bot._v1_backtest import load_curves
from bot._v2_backtest import clear_book
from bt import v2rs as v2rs_noh13

KREAL, CAP, N = 0.0195, 60.0, 10
A = pd.read_parquet("/tmp/l1/r3_arch_all.parquet").set_index("delivery_utc")
rec = pd.concat([pd.read_parquet(f) for f in sorted(ROOT.glob("runs/research/sizing/rec_*.parquet"))]).drop_duplicates("delivery_utc").set_index("delivery_utc")
archive = bk.newest_archive(bk.DEFAULT_HISTORY)
prices = bk.load_prices(archive); px = prices.set_index("delivery_utc")
spdf = prices.loc[prices.spread.notna(), ["delivery_utc", "spread"]].reset_index(drop=True)
H = pd.read_parquet(ROOT / "data/live_forecasts/hist_feat.parquet")
WA = (H.wind_anom.astype(float) / H.wind_anom.astype(float).std())


def with_drift(S):
    sh = {d: (cb.shift(spdf, S, d, 0.5, 10.0, 5, 15.0) or 0.0) for d in sorted(S.index.floor("D").unique())}
    return S + S.index.floor("D").map(sh).to_numpy()


ix = A.index.intersection(rec.index)
wa = WA.reindex(ix).fillna(0.0)
D0 = {"on": with_drift(A.on).reindex(ix), "off": with_drift(A.off).reindex(ix)}
ARMS = {}
for b, S in D0.items():
    ARMS[b] = S
    for k in (0.5, 1.0, 1.5):
        ARMS[f"{b}+wa{k}"] = S + k * wa
DL = (rec.d_hat + rec["shift"]).reindex(ix)
curves = load_curves(archive); curves = {t: curves[t] for t in ix if t in curves}


def run(name):
    S = rec.s_hat[ix] if name == "rec" else ARMS[name]
    lad = v2rs_noh13 if name == "rec" else rs.ladder
    out = {}
    for t in ix:
        cv = curves.get(t)
        if cv is None or not np.isfinite(px.at[t, "realised"]):
            continue
        ob = lad(float(S[t]), float(DL[t]), CAP, N, -500.0, 4000.0)
        if not ob:
            out[t] = 0.0; continue
        base, p, fills = clear_book(*cv, ob)
        net = sum(f if sd == "buy" else -f for (sd, _, _), f in zip(ob, fills))
        out[t] = net * (px.at[t, "realised"] - KREAL * net - (px.at[t, "da"] + (p - base)))
    s = pd.Series(out)
    return name, s.groupby(s.index.floor("D")).sum()


if __name__ == "__main__":
    print("wa coverage", (WA.reindex(ix).notna()).mean().round(3))
    with Pool(9) as pool:
        R = dict(pool.map(run, ["rec"] + list(ARMS)))
    D = pd.DataFrame(R); D.to_parquet(Path(__file__).parent / "out/hist_daily.parquet")
    print("days", len(D), D.index.min().date(), D.index.max().date()); print((D.sum() / 1e3).round(1).to_string())
