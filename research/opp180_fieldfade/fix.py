"""POST-HOC fix search (after fade.py killed every pre-registered fade). Same scoring as fade.py.
  FOLLOW_BETA : +20 MW * z_BETA (follow the field instead of fading it)
  EXT_BETA    : fade only when |z_BETA| > 1.5
  CROWDED     : when the field (z_BETA) points the same way as our own logged day net (06-23), cut our net toward 0
                by 20 MW * min(|z|,2)/2 per hour (never flips sign); else 0
  LEAD_FOLLOW : follow trailing-42d top-5 teams' summed beta (z-scored), 20 MW
  LEAD_FADE   : fade the bottom-10 teams' summed beta
  SAME_DAY    : (not gate-legal, diagnostic) corr(field imp_D, mean y_D) = field skill / impact sign
"""
import sys
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]
sys.argv = sys.argv[:2]
src = (Path(__file__).parent / "fade.py").read_text().split("pr(\"3)")[0]
exec(src)   # reuse panels, estimators, incr(), tstat(), pr()
out.clear()
W2 = 42
lead = np.full(nd, np.nan); lag = np.full(nd, np.nan)
for d in range(W2 + 2, nd):
    s = slice(d - 1 - W2, d - 1)
    b = np.linalg.lstsq(np.c_[np.ones(W2), Sy[s]], P[s], rcond=None)[0][1]
    rk = np.argsort(-P[s].sum(0))
    lead[d] = b[rk[:5]].sum() / cap[d - 2]; lag[d] = b[rk[-10:]].sum() / cap[d - 2]
zb = Z["BETA"]; zl, zg = zs(lead), zs(lag)
hrs = np.zeros(24); hrs[6:] = 1
nday = np.sign(Nh[:, 6:].sum(1))
crowd = np.where(np.sign(zb) == nday, np.minimum(np.abs(np.nan_to_num(zb)), 2) / 2 * 20, 0)
qc = -np.sign(Nh) * np.minimum(np.abs(Nh), crowd[:, None]) * hrs[None, :] * (180 / cap)[:, None]
C2 = {
    "FOLLOW_BETA": KM * np.clip(zb, -2, 2)[:, None] * hrs,
    "EXT_BETA": -KM * np.where(np.abs(zb) > 1.5, np.sign(zb), 0)[:, None] * hrs,
    "CROWDED": qc,
    "LEAD_FOLLOW": KM * np.clip(zl, -2, 2)[:, None] * hrs,
    "LEAD_FADE": -KM * np.clip(zg, -2, 2)[:, None] * hrs,
}
pr(f"== POST-HOC fixes, K={K}")
for e_ in ["r1", "r2", "r3"]:
    m = era == e_
    pr("   SAME_DAY %s corr(imp_D, ybar_D) %+.2f   (positive = field right on the day; impact would make it negative)" % (
        e_, np.corrcoef(imp[m], Yh[m].mean(1))[0, 1]))
res = []
for k, q in C2.items():
    p = incr(q); valid = ~np.isnan(zb)
    hm = valid & (era != "r3"); lm = valid & (era == "r3")
    th, tl = tstat(p[hm]), tstat(p[lm]); ex5 = np.sort(p[lm])[:-5].sum(); z_ = (th + tl) / np.sqrt(2)
    v = "PASS-A" if (th >= 2 and p[lm].mean() >= 0 and ex5 > 0) else ("PASS-B" if (np.sign(th) == np.sign(tl) and z_ >= 2) else "KILL")
    mj = lm & (np.array(days) >= "2027-05-01")
    pr("   %-11s hist %+7.1f (%+.2f) | r3 %+7.1f (%+.2f) ex-top5 %+.0fk | May-Jun %+.0f (%+.2f) | z %+.2f | %s" % (
        k, p[hm].mean(), th, p[lm].mean(), tl, ex5 / 1e3, p[mj].mean(), tstat(p[mj]), z_, v))
    res.append(dict(name=k, K=K, hist=p[hm].mean(), t_hist=th, r3=p[lm].mean(), t_r3=tl, ex5=ex5, z=z_, verdict=v))
pd.DataFrame(res).to_csv(Path(__file__).parent / f"out_fix_K{K}.csv", index=False)
(Path(__file__).parent / f"out_fix_K{K}.txt").write_text("\n".join(out) + "\n")
