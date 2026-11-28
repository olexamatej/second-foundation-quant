"""Proxy PnL (sf60_refit/vs_live.py: q = sgn·min(60,|Ŝ|/0.039), pnl = q·spread − 0.02q²) of each refit arm vs the
logged live Ŝ_v2r, on the logged live days. 'raw' = Ŝ_v2r; 'shift' = + v2rb drift shift on the arm's own Ŝ
(K 0.5, hl 10, cap 15; Jan 1.. live Ŝ of the same arm as residual history, frozen arm for the live side)."""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(Path(__file__).parent))
from bot import _v2rb_core as cb
import livedata as ld

lg = pd.DataFrame([json.loads(l) for l in open("/tmp/sfvm/v2rb_shat.jsonl")]); lg["t"] = pd.to_datetime(lg.delivery_utc, utc=True)
lg = lg.drop_duplicates("t", keep="last").set_index("t").s_hat
sp = ld.live_spreads().set_index("delivery_utc").spread
spdf = sp.rename("spread").rename_axis("delivery_utc").reset_index()
A = {k: pd.read_parquet(f"/tmp/sfrefit2/shat_{k}.parquet").s for k in ("s0_w1", "s14_w1", "s14_w2", "s1_w1", "s1_w2")}
j = lg.index.intersection(A["s0_w1"].index)
print("frozen-arm vs logged corr %.4f maxabs %.2e" % (np.corrcoef(A["s0_w1"][j], lg[j])[0, 1], (A["s0_w1"][j] - lg[j]).abs().max()))

def shifted(S):
    days = sorted(S.index.floor("D").unique())
    sh = {d: (cb.shift(spdf, S, d, 0.5, 10.0, 5, 15.0) or 0.0) for d in days}
    return S + S.index.floor("D").map(sh).to_numpy()

ix = lg.index.intersection(sp.index)
def pnl(S):
    S = S.reindex(ix).to_numpy(); q = np.sign(S) * np.minimum(60, np.abs(S) / 0.039)
    p = pd.Series(q * sp[ix].to_numpy() - 0.02 * q * q, index=ix); return p.groupby(ix.floor("D")).sum()
jul = pd.Timestamp("2025-07-01", tz="UTC")
def hit(S, sel): return (np.sign(S.reindex(ix)[sel]) == np.sign(sp[ix][sel])).mean()
rows = []
for mode in ("raw", "shift"):
    live = lg if mode == "raw" else shifted(A["s0_w1"])
    L = pnl(live)
    for k in ("s14_w1", "s14_w2", "s1_w1", "s1_w2"):
        S = A[k] if mode == "raw" else shifted(A[k])
        d = pnl(S) - L
        r = {"mode": mode, "arm": k}
        for lab, sel in (("all", d.index >= d.index.min()), ("JanJun", d.index < jul), ("Jul+", d.index >= jul)):
            x = d[sel]; r[f"{lab}_k"] = x.sum() / 1e3; r[f"{lab}_t"] = x.mean() / (x.std() / np.sqrt(len(x)))
        r["ex5_k"] = d.sort_values().iloc[:-5].sum() / 1e3
        r["hit_jul_arm"], r["hit_jul_live"] = hit(S, ix >= jul), hit(live, ix >= jul)
        r["live_total_k"] = L.sum() / 1e3; rows.append(r)
        if mode == "raw" and k == "s14_w1":
            pd.DataFrame({"live": L, "arm": pnl(S)}).to_csv(Path(__file__).with_name("daily_s14_w1.csv"))
pd.set_option("display.width", 200)
print(pd.DataFrame(rows).round(3).to_string(index=False))
