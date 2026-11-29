"""R2V4 stage 2: re-clear candidates vs baseline on live R2 base curves (research/sf_r5_nh/out/hours_base.pkl:
released curve minus our logged orders, hours 06-23 UTC with a full logged book, 2025-07-31..). Engine as
research/sf_r5_nh/evalc.py (bot._v2_backtest.clear_book, H13 ladder strategy_v2rs.ladder), realised' = real - K*(net-net_act).
Ŝ per arm from /tmp/r2v_R2V4/shat_*.parquet. Caps 60 and 180. Stats: paired daily Δ, NW-HAC t (harness bandwidth), blocks.
Run: .venv/bin/python -I research/deep_audit/r2v_R2V4/reclear.py"""
import pickle, sys
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[3]; sys.path.insert(0, str(ROOT))
from bot import strategy_v2rs as rs
from bot._v2_backtest import clear_book
LO, HI = -500.0, 4000.0
KS = (0.0087, 0.0195, 0.028)
recs = pickle.load(open(ROOT / "research/sf_r5_nh/out/hours_base.pkl", "rb"))
T = pd.DatetimeIndex([r["t"] for r in recs])
SH = {v: pd.read_parquet(f"/tmp/r2v_R2V4/shat_{v}.parquet").set_index("delivery_utc") for v in ["base", "nofeeds", "nothermal", "seas2"]}
old = pd.Series([r["s"] for r in recs], index=T)
b = SH["base"].s_final.reindex(T)
print(f"hours {len(recs)} days {len(set(T.floor('D')))} {T.min().date()}..{T.max().date()}; base recompute vs sf_r5_nh s_final: max|d| {np.nanmax(np.abs(b-old)):.4f}, nan {b.isna().sum()}")
ext = SH["base"].groupby("day").extras_used.first()
dd = sorted({str(t.date()) for t in T})
print(f"FULL-BRANCH CHECK (base arm): extras branch on {int(ext.reindex(dd).fillna(False).sum())}/{len(dd)} re-clear days; "
      f"nofeeds arm: {int(SH['nofeeds'].groupby('day').extras_used.first().reindex(dd).fillna(False).sum())}/{len(dd)}")
def run(s_vec, cap, off=None, weak=13.0):
    o0 = rs.OFF; rs.WEAK_S = weak
    if off is not None: rs.OFF = off
    out = np.zeros((len(recs), len(KS)))
    try:
        for j, (r, s) in enumerate(zip(recs, s_vec)):
            if not np.isfinite(s) or s == 0: continue
            bk = rs.ladder(float(s), r["d"], cap, 10, LO, HI)
            if not bk: continue
            _, pb, fb = clear_book(r["p"], r["S"], r["D"], bk)
            n = float(sum(f if o[0] == "buy" else -f for o, f in zip(bk, fb)))
            for i, k in enumerate(KS):
                out[j, i] = n * (r["real"] - k * (n - r["net_act"]) - pb)
    finally:
        rs.OFF = o0
    return pd.DataFrame(out, index=T, columns=KS).groupby(T.floor("D")).sum()
def nw_t(x):
    x = np.asarray(x, float); n = len(x); L = int(np.floor(4 * (n / 100) ** (2 / 9))); e = x - x.mean()
    v = e @ e / n + 2 * sum((1 - l / (L + 1)) * (e[l:] @ e[:-l]) / n for l in range(1, L + 1))
    return x.mean() / np.sqrt(v / n) if v > 0 else np.nan
BLK = [("Aug-Oct25", "2025-07-31", "2025-11-01"), ("Nov-Jan", "2025-11-01", "2026-02-01"), ("Feb-Apr26", "2026-02-01", "2026-05-01")]
def st(d):
    d = d.dropna(); ex5 = d.drop(d.nlargest(5).index)
    bl = [(nm, d[(d.index >= a) & (d.index < z)]) for nm, a, z in BLK]
    return dict(n=len(d), mean=d.mean(), t=nw_t(d), tot=d.sum(), ex5_mean=ex5.mean(), ex5_tot=ex5.sum(), pos=(d > 0).mean(),
                blocks=" ".join(f"{nm} {x.mean():+.0f} (t {nw_t(x):+.2f}, n{len(x)})" for nm, x in bl),
                same=sum(np.sign(x.mean()) == np.sign(d.mean()) for _, x in bl if len(x)))
S = lambda v: SH[v].s_final.reindex(T).to_numpy()
ARMS = {"seas2 (seasonal_k=2)": (S("seas2"), None), "agg_off=8": (S("base"), 8.0), "seas2+agg_off=8": (S("seas2"), 8.0),
        "extras+feeds OFF (nofeeds) [A-C, sign: ON minus OFF]": (S("nofeeds"), None),
        "thermal overlay OFF (feeds on) [A-B, ON minus OFF]": (S("nothermal"), None)}
Z = pd.read_csv("/tmp/r2v_R2V4/anom.csv").set_index("day").z
zz = pd.Series([str(t.date()) for t in T]).map(Z).fillna(0.0).to_numpy()
print(f"anom z coverage: {(zz != 0).mean():.3f} of hours")
for c in (3.0, 6.0):
    ARMS[f"load-solar-anom c={c:g}"] = (S("base") + c * zz, None)
rows = []
for cap in (60.0, 180.0):
    base = run(S("base"), cap)
    print(f"\n=== cap {cap:.0f} MW: baseline H13 re-cleared " + " ".join(f"K{k}: {base[k].mean():+.0f}/d" for k in KS))
    for nm, (s, off) in ARMS.items():
        alt = run(s, cap, off)
        dlt = (base - alt) if "ON minus OFF" in nm else (alt - base)
        r = st(dlt[0.0195])
        tk = " ".join(f"tK{k} {nw_t(dlt[k].dropna()):+.2f}" for k in KS)
        nz = int((dlt[0.0195].abs() > 1e-6).sum())
        print(f"{nm:52s} K.0195 mean {r['mean']:+7.0f}/d t {r['t']:+5.2f} tot {r['tot']/1e3:+7.0f}k ex5 {r['ex5_mean']:+6.0f}/d "
              f"({r['ex5_tot']/1e3:+.0f}k) pos {r['pos']:.2f} days≠0 {nz}/{r['n']} | {tk}\n    blocks: {r['blocks']} | same-sign {r['same']}/3")
        rows.append(dict(cap=cap, arm=nm, **{k: v for k, v in r.items()}, days_diff=nz))
        dlt.to_csv(f"/tmp/r2v_R2V4/daily_{int(cap)}_{nm.split()[0]}.csv")
pd.DataFrame(rows).to_csv("/tmp/r2v_R2V4/summary.csv", index=False)
