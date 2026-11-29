"""Q1/Q2: where does the 60 MW short bias come from? Output out/decomp.txt."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, pandas as pd
from load import hours, book, shat, OUT
pd.set_option("display.width", 200)
END = "2026-07-20"  # pinned: main-thread finding window and Ŝ recompute coverage
H = hours(); H = H[(H.cap == 60.0) & (H.day <= END)].copy()
last = H.day.max(); days = sorted(H.day.unique())
W = {"all60": days[0], "last100": days[-100], "last30": days[-30]}
H["m"] = H.day.str[:7]; H["blk"] = pd.cut(H.hour, [-1, 5, 9, 15, 19, 23], labels=["00-05", "06-09", "10-15", "16-19", "20-23"])
S = shat(); S["day"] = S.day.astype(str)
X = H.merge(S[["t", "s_v2r", "drift", "thermal", "s_final"]], on="t", how="left")
B = book(); X = X.merge(B.rename(columns={"da": "da_b", "real": "real_b"}), on=["day", "hour"], how="left")
X["share"] = X.net.fillna(0) / 60.0
out = []
def p(*a): out.append(" ".join(str(x) for x in a))
p("last settled day", last, "| windows", W)
for w, d0 in W.items():
    x = X[X.day >= d0]
    tr = x[x.hour >= 6]
    p(f"\n== {w} from {d0}: {x.day.nunique()} d")
    p(f" net share of cap (24h): {x.share.mean():+.3f} | 06-23 only: {tr.share.mean():+.3f} | mean spread all {x.spread.mean():+.2f}, 06-23 {tr.spread.mean():+.2f}"
      f" | share hours spread>0: {(tr.spread>0).mean():.3f} | our buy-hours share (06-23, traded): {(tr.side=='buy').sum()/tr.side.notna().sum():.3f}")
    c = x.dropna(subset=["s_final"])
    if len(c):
        c6 = c[c.hour >= 6]
        p(f" Ŝ coverage {c.day.nunique()} d (to {c.day.max()}), 06-23: mean s_v2r {c6.s_v2r.mean():+.2f} drift {c6.drift.mean():+.2f} thermal {c6.thermal.mean():+.2f} "
          f"s_final {c6.s_final.mean():+.2f} spread {c6.spread.mean():+.2f}; P(s_final>0) {(c6.s_final>0).mean():.3f} P(spread>0) {(c6.spread>0).mean():.3f}")
        for k in ["s_v2r", "drift", "thermal", "s_final"]:
            p(f"   {k}: hit(sign vs spread, 06-23) {(np.sign(c6[k])==np.sign(c6.spread)).mean():.3f}  corr {c6[k].corr(c6.spread):+.3f}")
p("\n== by month (60 MW, hours 06-23): our net share, mean spread, P(spread>0), Ŝ comps, buy share, fill by side")
g = X[X.hour >= 6].groupby("m")
T = pd.DataFrame({"days": g.day.nunique(), "share": g.share.mean(), "spread": g.spread.mean(), "Pspr>0": g.spread.apply(lambda s: (s > 0).mean()),
                  "s_v2r": g.s_v2r.mean(), "drift": g.drift.mean(), "thermal": g.thermal.mean(), "s_final": g.s_final.mean(),
                  "P(Ŝ>0)": g.s_final.apply(lambda s: (s.dropna() > 0).mean() if s.notna().any() else np.nan),
                  "buyHrs": g.side.apply(lambda s: (s == "buy").sum() / max(1, s.notna().sum()))})
for sd in ("buy", "sell"):
    y = X[(X.hour >= 6) & (X.side == sd)].groupby("m")
    T[f"fill_{sd}"] = y.filled.sum() / y.mw.sum()
p(T.round(3).to_string())
p("\n== by block, last100 vs all60: share, spread, buy-hour share, fill by side")
for w in ("all60", "last100", "last30"):
    x = X[X.day >= W[w]]; g = x.groupby("blk", observed=True)
    T = pd.DataFrame({"share": g.share.mean(), "spread": g.spread.mean(), "Pspr>0": g.spread.apply(lambda s: (s > 0).mean()),
                      "buyHrs": g.side.apply(lambda s: (s == "buy").sum() / max(1, s.notna().sum()))})
    for sd in ("buy", "sell"):
        y = x[x.side == sd].groupby("blk", observed=True); T[f"fill_{sd}"] = y.filled.sum() / y.mw.sum()
    p(f"-- {w}"); p(T.round(3).to_string())
X.to_parquet(OUT / "hourly.parquet")
(OUT / "decomp.txt").write_text("\n".join(out)); print("\n".join(out))

# ---- component attribution (06-23 UTC, hours with Ŝ): sign share and mean, with each component removed
out2 = []
def q(*a): out2.append(" ".join(str(x) for x in a))
Y = X[(X.hour >= 6) & X.s_final.notna()].copy()
Y["no_drift"] = Y.s_final - Y.drift; Y["no_thermal"] = Y.s_final - Y.thermal
q("\n== component attribution, 06-23 UTC")
q("window | days | spread | s_v2r | drift | thermal | s_final | P(Ŝ>0) | P(no_drift>0) | P(no_thermal>0) | P(v2r>0) | P(spr>0) | hit s_final | hit v2r | ord share")
for w, d0 in W.items():
    y = Y[Y.day >= d0]
    hit = lambda k: (np.sign(y[k]) == np.sign(y.spread)).mean()
    ords = (np.where(y.side == "buy", y.mw, -y.mw) / 60)[y.side.notna()].mean()
    q(f"{w} | {y.day.nunique()} | {y.spread.mean():+.2f} | {y.s_v2r.mean():+.2f} | {y.drift.mean():+.2f} | {y.thermal.mean():+.2f} | {y.s_final.mean():+.2f} | "
      f"{(y.s_final>0).mean():.3f} | {(y.no_drift>0).mean():.3f} | {(y.no_thermal>0).mean():.3f} | {(y.s_v2r>0).mean():.3f} | {(y.spread>0).mean():.3f} | {hit('s_final'):.3f} | {hit('s_v2r'):.3f} | {ords:+.3f}")
q("\n== daily: corr(component daily mean, daily mean spread 06-23)")
dd = Y.groupby("day").agg(spread=("spread", "mean"), s_v2r=("s_v2r", "mean"), drift=("drift", "mean"), thermal=("thermal", "mean"), s_final=("s_final", "mean"))
for w, d0 in W.items():
    z = dd[dd.index >= d0]
    q(w, " ".join(f"{k} {z[k].corr(z.spread):+.3f}" for k in ["s_v2r", "drift", "thermal", "s_final"]))
q("\n== by month 06-23: spread, s_v2r, drift, thermal, s_final, P(Ŝ>0), P(spr>0), hit")
g = Y.groupby("m")
T = pd.DataFrame({"d": g.day.nunique(), "spread": g.spread.mean(), "s_v2r": g.s_v2r.mean(), "drift": g.drift.mean(), "thermal": g.thermal.mean(),
                  "s_final": g.s_final.mean(), "P(Ŝ>0)": g.s_final.apply(lambda s: (s > 0).mean()), "P(spr>0)": g.spread.apply(lambda s: (s > 0).mean()),
                  "hit": g.apply(lambda y: (np.sign(y.s_final) == np.sign(y.spread)).mean())})
q(T.round(2).to_string())
q("\n== last100 by block 06-23: spread vs Ŝ comps, hit")
y = Y[Y.day >= W["last100"]]; g = y.groupby("blk", observed=True)
q(pd.DataFrame({"spread": g.spread.mean(), "s_v2r": g.s_v2r.mean(), "drift": g.drift.mean(), "thermal": g.thermal.mean(), "s_final": g.s_final.mean(),
                "hit": g.apply(lambda y: (np.sign(y.s_final) == np.sign(y.spread)).mean())}).round(2).to_string())
(OUT / "decomp.txt").write_text("\n".join(out + out2)); print("\n".join(out2))
