"""Stage 2: pre-registered C1..C4 vs HB14 baseline B0 (round4_E1.md), tuning 2025-12-01..2026-04-25 and holdout
2026-04-26..2026-10-11, at book cap 60 and 180. Hours with an HB14 shift only (rows with hb_amt != 0). REPLAY.
Also parity: on HB14-live q60 days (09-10..10-02) the B0 book must equal the logged orders."""
import pickle, sys
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE))
import geo  # noqa: E402
from geo import geo_book, pnl, blk, BLKN  # noqa: E402

F = [r for r in pickle.load(open("/tmp/r4_E1/frame.pkl", "rb")) if r["day"] >= "2025-12-01" and r["hb_amt"] != 0.0]
CAND = {"B0": (0.0, {}), "C1": (0.5, {}), "C2": (0.0, dict(off_p=5.0)), "C3": (0.0, dict(frac=0.7)), "C4": (0.5, dict(off_p=5.0))}
par = []
rows = []
for r in F:
    if "2026-09-10" <= r["day"] <= "2026-10-02":
        lo = sorted(r["orders"]); bo = sorted(geo_book(r["s"], r["d_hb"]))
        par.append(len(lo) == len(bo) and all(a[0] == b[0] and abs(a[1] - b[1]) < 0.02 and abs(a[2] - b[2]) < 0.01 for a, b in zip(lo, bo)))
    for cap in (60.0, 180.0):
        for name, (dl, kw) in CAND.items():
            d = r["d_hb"] + dl * r["hb_amt"]  # λ = 1 + dl on the HB14 shift
            net, q, e, pc = pnl(r, geo_book(r["s"], d, cap=cap, **kw))
            rows.append(dict(day=r["day"], blk=blk(r["hour"]), side="B" if r["s"] > 0 else "S", cap=int(cap), v=name, e=e, fill=abs(net), q=q))
X = pd.DataFrame(rows); X.to_parquet("/tmp/r4_E1/eval.parquet")
out = [f"parity B0 book == logged orders on HB14-live q60 days: {np.mean(par):.3f} of {len(par)} hours"]
for cap in (60, 180):
    dd = X[X.cap == cap].groupby(["day", "v"]).e.sum().unstack()
    for lab, m in (("TUNE 12-01..04-25", dd.index <= "2026-04-25"), ("HOLDOUT 04-26..10-11", dd.index >= "2026-04-26")):
        D = dd[m]
        out.append(f"\n[cap {cap}] {lab}: n {len(D)} d, B0 {D.B0.mean():,.0f} €/d (t {geo.hac_t(D.B0.values):+.2f})")
        for c in ("C1", "C2", "C3", "C4"):
            s = geo.stats(D[c] - D.B0)
            out.append(f"  {c}: Δ {s['d']:+7.0f} €/d  HAC t {s['t']:+.2f}  ex-top5 {s['ex5']:+9,.0f}  Δ>0 {s['pos']:.2f}  months {s['months']}")
    # block × side Δ €/day (cap) both windows
    for lab, m in (("TUNE", X.day <= "2026-04-25"), ("HOLD", X.day >= "2026-04-26")):
        Y = X[(X.cap == cap) & m]; nd = Y.day.nunique()
        g = Y.groupby(["v", "blk", "side"]).e.sum().unstack("v") / nd
        g = g.sub(g.B0, axis=0).drop(columns="B0"); g.index = [f"{BLKN[i]}{s}" for i, s in g.index]
        out.append(f"[cap {cap}] {lab} Δ€/day by block×side:\n" + g.round(0).astype(int).T.to_string())
Path("/tmp/r4_E1/eval.txt").write_text("\n".join(out)); print("\n".join(out))
