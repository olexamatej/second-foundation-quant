"""2023-07..2024-12 gate-engine test of lag1 ON / OFF / HALF (DA-curve re-clear + realised self-impact k 0.0195, as
research/leaders60/bt.py), 60 MW, 10 orders, live book ladder = bot/strategy_v2rs.ladder (v2rs split + H13).
Per arm: Ŝ' = Ŝ_arm + v2rb drift shift computed on the arm's OWN Ŝ history (K 0.5, hl 10, min 5, cap 15), i.e. the
lag-free drift store for OFF as on the VM. Limits off D̂ + v2rd shift from runs/research/sizing/rec_*.parquet.
Arms *_nd = no drift shift (the archive 'rec' base is v2rd mode, i.e. no drift). No thermal term (archive has no thermal_merit inputs). Also 'rec' = recorded Ŝ (leaders60 base) for reproduction.
-> /tmp/sfrefit2/r3_arch_daily.parquet"""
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
from bt import v2rs as v2rs_noh13  # crowd180 v2rs (no H13), the leaders60 'base' book

KREAL, CAP, N = 0.0195, 60.0, 10
A = pd.read_parquet("/tmp/sfrefit2/r3_arch_all.parquet").set_index("delivery_utc")
rec = pd.concat([pd.read_parquet(f) for f in sorted(ROOT.glob("runs/research/sizing/rec_*.parquet"))]).drop_duplicates("delivery_utc").set_index("delivery_utc")
archive = bk.newest_archive(bk.DEFAULT_HISTORY)
prices = bk.load_prices(archive); px = prices.set_index("delivery_utc")
spdf = prices.loc[prices.spread.notna(), ["delivery_utc", "spread"]].reset_index(drop=True)


def with_drift(S):
    days = sorted(S.index.floor("D").unique())
    sh = {d: (cb.shift(spdf, S, d, 0.5, 10.0, 5, 15.0) or 0.0) for d in days}
    return S + S.index.floor("D").map(sh).to_numpy()


ix = A.index.intersection(rec.index)
RAW = {"on": A.on, "off": A.off, "half": (A.on + A.off) / 2}
ARMS = {**{k: with_drift(v).reindex(ix) for k, v in RAW.items()}, **{k + "_nd": v.reindex(ix) for k, v in RAW.items()}}
print("ON (no drift) vs recorded v2rd Ŝ corr %.6f maxabs %.2e" % (np.corrcoef(ARMS["on_nd"], rec.s_hat[ix])[0, 1], (ARMS["on_nd"] - rec.s_hat[ix]).abs().max()))
DL = (rec.d_hat + rec["shift"]).reindex(ix)
curves = load_curves(archive); curves = {t: curves[t] for t in ix if t in curves}
_G = {}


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
        ob = [(sd, p, v) for sd, p, v in ob]
        base, p, fills = clear_book(*cv, ob)
        net = sum(f if sd == "buy" else -f for (sd, _, _), f in zip(ob, fills))
        da = px.at[t, "da"] + (p - base)
        out[t] = net * (px.at[t, "realised"] - KREAL * net - da)
    s = pd.Series(out)
    return name, s.groupby(s.index.floor("D")).sum()


if __name__ == "__main__":
    with Pool(7) as pool:
        R = dict(pool.map(run, ["rec", "on", "off", "half", "on_nd", "off_nd", "half_nd"]))
    D = pd.DataFrame(R); D.to_parquet("/tmp/sfrefit2/r3_arch_daily.parquet")
    print("days", len(D), D.index.min().date(), D.index.max().date(), "totals k", (D.sum() / 1e3).round(1).to_dict())
