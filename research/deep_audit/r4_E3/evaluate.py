"""E3 step 2: frozen candidates C1-C4 vs flat Q60-HB14 (night off), TUNE and HOLDOUT, game cap 180 and book cap 60."""
import sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import load, reclear, pnl, stats, TUNE, HOLD, BLKN  # noqa: E402

recs, H = load()
hr = H.hour.to_numpy(); day = hr >= 6
BLOCK = {"C1": {1: 45, 2: 100, 3: 45, 4: 30}, "C2": {1: 30, 2: 120, 3: 30, 4: 30}}
C3 = {6: 45, 7: 60, 8: 0, 9: 45, **{h: 120 for h in range(10, 16)}, 16: 90, 17: 60, 18: 60, **{h: 0 for h in range(19, 24)}}
sched = {
    "C1 BLOCK-TILT": np.array([BLOCK["C1"].get(b, 0) for b in H.blk], float),
    "C2 MID120": np.array([BLOCK["C2"].get(b, 0) for b in H.blk], float),
    "C3 DP-HOUR": np.array([C3.get(h, 0) for h in hr], float),
    "C4 NIGHT-ON-HB14": np.full(len(H), 60.0),
}
base = np.where(day, 60.0, 0.0)
nb, pb, qb = reclear(recs, base); Pb = pnl(H, nb, pb)
out = []
for w, win in (("TUNE", TUNE), ("HOLD", HOLD)):
    st = stats(H, Pb, win)
    out.append(f"BASE Q60-HB14 {w}: n {st['n']} {st['mean']:+,.0f} €/d t {st['t']:+.2f}  months {st['months']}  mean|MW| day-hrs {np.abs(nb[day & ((H.day >= win[0]) & (H.day <= win[1])).to_numpy()]).mean():.1f}")
# HB14 vs plain anchor sanity (Q60): should be + on hb days
n0, p0, _ = reclear(recs, base, anchor="d0"); P0 = pnl(H, n0, p0)
for w, win in (("TUNE", TUNE), ("HOLD", HOLD)):
    st = stats(H, Pb - P0, win); out.append(f"sanity HB14 − plain anchor @Q60 {w}: {st['mean']:+,.0f} €/d t {st['t']:+.2f}")
rows = []
for name, cap in sched.items():
    for gc in (180, 60):
        c = np.minimum(cap, gc)
        n, pc, q = reclear(recs, c); P = pnl(H, n, pc); dh = P - Pb
        r = dict(cand=name, cap=gc, sumcap=c[:24].sum() if False else float(np.unique(np.c_[hr, c], axis=0)[:, 1].sum()))
        for w, win in (("T", TUNE), ("H", HOLD)):
            st = stats(H, dh, win)
            m = ((H.day >= win[0]) & (H.day <= win[1])).to_numpy()
            r.update({f"{w}_d": st["mean"], f"{w}_t": st["t"], f"{w}_ex5": st["ex5"], f"{w}_pos": st["pos"], f"{w}_mo": st["months"],
                      f"{w}_mw": np.abs(n[m]).sum() / H.day[m].nunique(), f"{w}_mwb": np.abs(nb[m]).sum() / H.day[m].nunique()})
            # by block contribution (€/day)
            r[f"{w}_blk"] = " ".join(f"{BLKN[b]}:{dh[m & (H.blk.to_numpy() == b)].sum() / H.day[m].nunique():+.0f}" for b in range(5))
        T, Hd = r["T_t"], r["H_t"]
        r["pass"] = bool(T >= 2 and np.sign(r["H_d"]) == np.sign(r["T_d"]) and Hd >= 1.5 and r["T_ex5"] > 0 and r["H_ex5"] > 0)
        rows.append(r)
        out.append(f"{name:18s} cap{gc}: ΣMWcap {r['sumcap']:.0f} | TUNE {r['T_d']:+,.0f} t {r['T_t']:+.2f} ex5 {r['T_ex5']/1e3:+.1f}k pos {r['T_pos']:.2f} mo {r['T_mo']} MWh/d {r['T_mw']:.0f} vs {r['T_mwb']:.0f}"
                   f" | HOLD {r['H_d']:+,.0f} t {r['H_t']:+.2f} ex5 {r['H_ex5']/1e3:+.1f}k pos {r['H_pos']:.2f} mo {r['H_mo']} MWh/d {r['H_mw']:.0f} vs {r['H_mwb']:.0f} | pass {r['pass']}")
        out.append(f"    blocks TUNE {r['T_blk']} | HOLD {r['H_blk']}")
pd.DataFrame(rows).to_csv("/tmp/r4_E3/eval.csv", index=False)
# holdout monthly Δ for each candidate at 180
print("\n".join(out))
