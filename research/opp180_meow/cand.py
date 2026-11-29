"""Meow-mimic increments over our book. Linear proxy with own impact.
r3 (live, 180 MW): on top of logged hourly net q_us; y_clean = y + K*q_us; pnl(q) = q*(y_clean - K*q); q' = clip(q_us + d).
hist (r2 2025-07-31..2026-11-22, re-scored standalone at 180): pnl = d*(y - K*d), the increment alone.
Tier A: t_hist>=2, live not worse, ex-top-5>0. Tier B: same sign, z=(t_h+t_l)/sqrt2>=2."""
import sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).parent)); from feats import build
CUT = "2027-06-28"
h = build(); h = h[h.day <= CUT].copy()
h["wl_c"] = h.wind_lvl - h.groupby("phase").wind_lvl.transform("mean")  # NB: phase mean (look-ahead, only in post-hoc C5)
# trailing (gate-legal) demean of fd_lvl: mean of fd_lvl over days D-60..D-2
dl = h.groupby("day").fd_lvl.first(); dl.index = pd.to_datetime(dl.index)
tr = dl.asfreq("D").rolling(60, min_periods=20).mean().shift(2)
h["fd_lvl_dm"] = h.fd_lvl - tr.reindex(pd.to_datetime(h.day)).fillna(0).values

CANDS = {
 "C1 FDL10: 10 MW per 10EUR of day-mean fd": lambda x: 10 * x.fd_lvl,
 "C1b FDL20 (EQF-size)": lambda x: 20 * x.fd_lvl,
 "C1c FDL10 trailing-demeaned": lambda x: 10 * x.fd_lvl_dm,
 "C2 FD10 hourly fd (lead180 FD_0.5-like)": lambda x: 10 * x.fd,
 "C3 FDS30 fd_shape only (Meow load)": lambda x: 30 * x.fd_shape,
 "C4 W4 10 x wind_dev4 (Meow r3 early)": lambda x: 10 * x.w4,
 "C5 MEOW post-hoc: 13 fd_lvl + 30 fd_shape - 6.6 wind_lvl_c": lambda x: 13 * x.fd_lvl + 30 * x.fd_shape - 6.6 * x.wl_c,
 "C6 LONG27 constant +27 MW": lambda x: 27.0 + 0 * x.y,
}

def tstat(s): return s.mean() / s.std(ddof=1) * np.sqrt(len(s))

def run(K):
    out = []
    for name, f in CANDS.items():
        d = f(h).fillna(0).values
        hist = h.phase.values == "r2"; live = (h.phase.values == "r3") & h.q_us.notna().values
        ph = pd.Series(d * (h.y.values - K * d)).where(hist).groupby(h.day.values).sum()[lambda s: s.index < "2026-11-23"]
        q = h.q_us.fillna(0).values; yc = h.y.values + K * q
        qn = np.clip(q + d, -180, 180)
        dl_ = (qn * (yc - K * qn) - q * h.y.values)
        pl = pd.Series(dl_).where(live).groupby(h.day.values).sum()[lambda s: s.index >= "2026-11-23"]
        th, tl = tstat(ph), tstat(pl)
        ex5 = pl.drop(pl.nlargest(5).index).mean()
        z = (th + tl) / np.sqrt(2) if np.sign(th) == np.sign(tl) else np.nan
        mons = pl.groupby(pl.index.str[:7]).mean()
        mj = pl[pl.index >= "2027-03-01"]
        tierA = th >= 2 and pl.mean() >= 0 and ex5 > 0
        tierB = (z >= 2) if not np.isnan(z) else False
        out.append(dict(K=K, cand=name, hist=ph.mean(), t_hist=th, live=pl.mean(), t_live=tl, ex5=ex5, z=z,
                        live_MarJun=mj.mean(), t_MarJun=tstat(mj), mon_pos=f"{(mons>0).sum()}/{len(mons)}",
                        months=" ".join(f"{m[2:]}:{v:+.0f}" for m, v in mons.items()),
                        verdict="PASS_A" if tierA else ("PASS_B" if tierB else "KILL")))
    return pd.DataFrame(out)

if __name__ == "__main__":
    pd.set_option("display.width", 250); pd.set_option("display.max_colwidth", 70)
    print(f"data: r2 hist {h[h.phase=='r2'].day.min()}..{h[h.phase=='r2'].day.max()}, r3 live {h[h.phase=='r3'].day.min()}..{h[h.phase=='r3'].day.max()}")
    res = pd.concat([run(0.0195), run(0.03)])
    res.to_csv(Path(__file__).parent / "out_cand.csv", index=False)
    print(res.drop(columns="months").round(2).to_string(index=False))
    print(); print(res[res.K == 0.0195][["cand", "months"]].to_string(index=False))
