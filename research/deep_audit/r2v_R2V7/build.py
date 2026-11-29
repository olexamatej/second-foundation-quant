"""R2V7: non-monotone |Ŝ| sizing, residual forecast, contrarian probe, order shape. REPLAY on captured R2 curves.
Inputs: research/sf_r5_nh/out/hours_base.pkl (base curves with our book stripped, 2025-07-31..2026-04-25, hours 06-23),
data/krejzac spread components via /tmp/R1_opus/hours.pkl (fund/residual per hour), sf_r5_nh/out/hours.parquet (decoded net).
Run: .venv/bin/python -I research/deep_audit/r2v_R2V7/build.py   -> /tmp/r2v_R2V7/hourly.parquet
"""
import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from bot import strategy_v2rs as rs  # noqa: E402
from bot._v2_backtest import clear_book  # noqa: E402

K = 0.0195
LO, HI = -500.0, 4000.0
OUT = Path("/tmp/r2v_R2V7")
NH = ROOT / "research/sf_r5_nh/out"
recs = pickle.load(open(NH / "hours_base.pkl", "rb"))
H = pd.DataFrame([{k: v for k, v in r.items() if k not in ("p", "S", "D")} for r in recs]).set_index("t")

# components (krejzac dashboard), crowd net (decoded curves)
M = pd.read_pickle("/tmp/R1_opus/hours.pkl")
M.index = pd.to_datetime(M.day).dt.tz_localize("UTC") + pd.to_timedelta(M.hr, "h")
cr = pd.read_parquet(NH / "hours.parquet")
cr.index = pd.to_datetime(cr.day).dt.tz_localize("UTC") + pd.to_timedelta(cr.hour, "h")
for c in ["fund", "residual", "sp"]:
    H[c] = M[c].reindex(H.index).to_numpy()
H["net"] = cr.net.reindex(H.index).to_numpy()
H["crowd"] = cr.crowd.reindex(H.index).to_numpy()
H["load_fc"] = cr.load_fc.reindex(H.index).to_numpy()
H["net_l1"] = cr.net.reindex(H.index - pd.Timedelta(days=1)).to_numpy()
H["crowd_l1"] = cr.crowd.reindex(H.index - pd.Timedelta(days=1)).to_numpy()
# residual known at the D-1 12:00 gate: D-2 (dashboard settles with a lag); same hour and day mean
H["res_l2"] = M.residual.reindex(H.index - pd.Timedelta(days=2)).to_numpy()
rdm = M.residual.groupby(M.index.floor("D")).mean()
H["res_dm2"] = (H.index.floor("D") - pd.Timedelta(days=2)).map(rdm).to_numpy()


def run(s_vec, cap=60.0, frac=None, off=None, weak=13.0, sc=None):
    """Hourly (pnl at real, net MW, avg price) for the live ladder built from s_vec; returns net and n*(real-pb)."""
    rs.WEAK_S = weak
    f0, o0 = rs.FRAC, rs.OFF
    n_out = np.zeros(len(recs)); g_out = np.zeros(len(recs))
    for j, (r, s) in enumerate(zip(recs, s_vec)):
        if not np.isfinite(s) or s == 0:
            continue
        rs.FRAC = f0 if frac is None else (frac[j] if hasattr(frac, "__len__") else frac)
        rs.OFF = o0 if off is None else off
        bk = rs.ladder(float(s), r["d"], cap, 10, LO, HI)
        if sc is not None:
            bk = [(a, p, m * sc[j]) for a, p, m in bk]
        bk = [b for b in bk if b[2] > 1e-9]
        if not bk:
            continue
        _, pb, fb = clear_book(r["p"], r["S"], r["D"], bk)
        n = float(sum(f if o[0] == "buy" else -f for o, f in zip(bk, fb)))
        n_out[j] = n
        g_out[j] = n * (r["real"] - pb)
    rs.WEAK_S, rs.FRAC, rs.OFF = 13.0, f0, o0
    return n_out, g_out


if __name__ == "__main__":
    s = H.s.to_numpy()
    for cap in (60.0, 180.0):
        n, g = run(s, cap)
        H[f"n_b{cap:g}"] = n
        H[f"g_b{cap:g}"] = g
        print("base", cap, "mean/day gross", pd.Series(g, H.index).groupby(H.day).sum().mean(), flush=True)
    # order shape: FRAC (aggressive share) and OFF
    for fr in (0.0, 0.3, 0.7, 1.0):
        for cap in (60.0, 180.0):
            n, g = run(s, cap, frac=fr)
            H[f"n_f{fr}_{cap:g}"], H[f"g_f{fr}_{cap:g}"] = n, g
        print("frac", fr, flush=True)
    for of in (10.0, 40.0):
        n, g = run(s, 60.0, off=of)
        H[f"n_o{of:g}_60"], H[f"g_o{of:g}_60"] = n, g
    H.to_parquet(OUT / "hourly.parquet")
    print("saved", len(H), H.day.nunique(), "days; components coverage", H.residual.notna().mean())
