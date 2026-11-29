"""R2V5 follow-up: b3 (halve Ŝ when lag-1 crowd agrees) vs size controls and neighbours. Same engine as search.py."""
import pickle, sys
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[3]; sys.path.insert(0, str(ROOT))
from bot import strategy_v2rs as rs
from bot._v2_backtest import clear_book
CAP = float(sys.argv[1]); LO, HI = -500.0, 4000.0; KS = (0.0087, 0.0195, 0.028)
recs = pickle.load(open(ROOT / "research/sf_r5_nh/out/hours_base.pkl", "rb"))
H = pd.read_parquet("/tmp/r2v_R2V5/feat.parquet")
s = H.s_final.to_numpy()
def run(v):
    rs.WEAK_S = 13.0; out = np.zeros((len(recs), 3))
    for j, (r, x) in enumerate(zip(recs, v)):
        if not np.isfinite(x) or x == 0: continue
        bk = rs.ladder(float(x), r["d"], CAP, 10, LO, HI)
        if not bk: continue
        _, pb, fb = clear_book(r["p"], r["S"], r["D"], bk)
        n = float(sum(f if o[0] == "buy" else -f for o, f in zip(bk, fb)))
        for i, k in enumerate(KS): out[j, i] = n * (r["real"] - k * (n - r["net_act"]) - pb)
    return pd.DataFrame(out, index=H.index, columns=[f"K{k}" for k in KS])
def hac_t(x):
    x = np.asarray(x, float); n = len(x); L = int(4 * (n / 100) ** (2 / 9)); e = x - x.mean()
    v = e @ e / n + 2 * sum((1 - l / (L + 1)) * (e[l:] @ e[:-l] / n) for l in range(1, L + 1)); return x.mean() / np.sqrt(v / n)
B = [("Aug-Oct", "2025-07-31", "2025-11-01"), ("Nov-Jan", "2025-11-01", "2026-02-01"), ("Feb-Apr", "2026-02-01", "2026-05-01")]
agree_dm = np.sign(H.crowd_dm1.to_numpy()) == np.sign(s)
agree_h = np.sign(H.crowd_l1.to_numpy()) == np.sign(s)
agree_net = np.sign(H.net_dm1.to_numpy()) == np.sign(s)
rng = np.random.default_rng(0)
dk = H.day.to_numpy(); ud = np.unique(dk)
V = {
 "b3 ref: x0.5 if crowd_dm1 agrees": np.where(agree_dm, s / 2, s),
 "b3n x0.75 if agrees": np.where(agree_dm, 0.75 * s, s),
 "b3n x0 (skip) if agrees": np.where(agree_dm, 0, s),
 "b3n hour-level crowd_l1 agrees": np.where(agree_h, s / 2, s),
 "b3n net_dm1 (incl us) agrees": np.where(agree_net, s / 2, s),
 "b3n x0.5 if |crowd_dm1|>median & agrees": np.where(agree_dm & (np.abs(H.crowd_dm1) > np.nanmedian(np.abs(H.crowd_dm1))), s / 2, s),
 "CTL x0.5 if crowd DISagrees": np.where(~agree_dm, s / 2, s),
 "CTL x0.5 all hours": s / 2,
}
share = agree_dm.mean(); res = []
for i in range(3):  # random same-share day-level halving
    pick = set(rng.choice(ud, int(round(share * len(ud))), replace=False))
    V[f"CTL random-days x0.5 (share {share:.2f}) seed{i}"] = np.where(np.isin(dk, list(pick)), s / 2, s)
base = run(s)
print(f"cap {CAP:g}; agree share (hours) {share:.2f}")
for nm, v in V.items():
    d = (run(v) - base); row = []
    for k in KS:
        x = d[f"K{k}"].groupby(d.index.floor("D")).sum(); row.append((x.mean(), hac_t(x)))
    x = d["K0.0195"].groupby(d.index.floor("D")).sum()
    bl = " ".join(f"{b} {x[(x.index>=a)&(x.index<c)].mean():+6.0f}" for b, a, c in B)
    print(f"{nm:46s} {row[1][0]:+6.0f}/d t {row[1][1]:+5.2f} tot {x.sum()/1e3:+5.0f}k ex5 {x.drop(x.nlargest(5).index).sum()/1e3:+5.0f}k pos {(x>0).mean():.2f} | {bl} | K.0087 {row[0][0]:+.0f} t {row[0][1]:+.2f} K.028 {row[2][0]:+.0f} t {row[2][1]:+.2f}", flush=True)
