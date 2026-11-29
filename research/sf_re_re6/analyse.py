"""re6 analysis of out/k.csv and out/reclear.csv. Run: .venv/bin/python -I research/sf_re_re6/analyse.py"""
from pathlib import Path
import numpy as np, pandas as pd
O = Path(__file__).resolve().parent / "out"
K = pd.read_csv(O / "k.csv"); R = pd.read_csv(O / "reclear.csv")
K["month"] = K.day.str[:7]
K["blk"] = pd.cut(K.hour, [-1, 5, 9, 15, 19, 23], labels=["00-05", "06-09", "10-15", "16-19", "20-23"])
K["phase"] = np.where(K.day < "2025-07-31", "20MW", "60MW")
for X in (6, 20, 60, 120):
    K[f"K{X}"] = (K[f"Kb{X}"] + K[f"Ks{X}"]) / 2
pd.set_option("display.width", 200)
print("== K (EUR/MWh per MW, market order on curve without us), median; n hours", len(K), "days", K.day.nunique())
print(K.groupby("month")[["K6", "K20", "K60", "K120", "Kb60", "Ks60"]].median().round(4))
print(K.groupby("blk", observed=True)[["K6", "K20", "K60", "K120", "Kb60", "Ks60"]].median().round(4))
print(K.groupby("phase")[["K6", "K20", "K60", "K120"]].agg(["median", "mean"]).round(4))
print("blk x phase K60 median"); print(K.pivot_table(index="blk", columns="phase", values="K60", aggfunc="median", observed=True).round(4))
print("share K60==0 (flat step)", (K.K60 == 0).mean().round(3), " K60 p10/p50/p90", K.K60.quantile([.1, .5, .9]).round(4).values)

def stat(x):
    x = x.dropna(); n = len(x); m = x.mean(); t = m / (x.std(ddof=1) / np.sqrt(n)) if n > 2 else np.nan
    xs = x.sort_values(); ex = xs.iloc[:-5].mean() if n > 5 else np.nan  # drop top-5 days
    return n, m, t, ex

R["phase"] = np.where(R.day < "2025-07-31", "20MW", "60MW")
R60 = R[R.phase == "60MW"]
print("\n== own impact (DA moved against us, EUR/MWh) by phase/month")
R["imp_cost"] = R.own_imp * R["ACT|mwh"]
print(R.groupby("phase").agg(hours=("own_imp", "size"), imp_med=("own_imp", "median"), imp_mean=("own_imp", "mean"),
      cost_day_k=("imp_cost", lambda x: x.sum() / 1e3)).round(3))
dd = R.groupby(["phase", "day"]).imp_cost.sum().groupby("phase").mean()
print("own impact cost per day EUR", dd.round(0).to_dict())
print(R60.assign(m=R60.day.str[:7]).groupby("m").agg(imp=("own_imp", "median"), q=("q", "mean")).round(2))

for per, lo, hi in [("60MW 07-31..12-07", "2025-07-31", "2026"), ("09-04..12-07", "2025-09-04", "2026"),
                    ("09-04..10-29", "2025-09-04", "2025-10-30"), ("11-09..12-07", "2025-11-09", "2026")]:
    g = R[(R.day >= lo) & (R.day < hi)]
    cols = [c for c in g.columns if "|0" in c and not c.endswith("mwh")]
    D = g.groupby("day")[cols].sum()
    print(f"\n== {per}: days {len(D)}; PnL EUR/day and paired diff vs ACT (t, ex-top5)")
    rows = []
    for c in cols:
        name, kr = c.split("|")
        n, m, t, ex = stat(D[c]); n2, md, td, exd = stat(D[c] - D[f"ACT|{kr}"])
        mwh = g[f"{name}|mwh"].sum()
        rows.append(dict(book=name, kr=kr, pnl_day=round(m), t=round(t, 2), ex5=round(ex), d_vs_act=round(md), t_d=round(td, 2),
                         d_ex5=round(exd), eur_per_mwh=round(D[c].sum() / mwh, 2) if mwh else np.nan))
    print(pd.DataFrame(rows).sort_values(["kr", "book"]).to_string(index=False))

# 20 MW phase books at 20 vs 60
g = R[R.phase == "20MW"]
D = g.groupby("day")[[c for c in g.columns if c.startswith("MKT") and c.endswith("|0.0")] + ["ACT|0.0"]].sum()
print("\n== 20 MW phase (05-16..07-30) days", len(D)); print((D.mean()).round(0).to_dict())

# skill: hit rate of side vs (real-base) and edge per MWh at small size
for ph, g in R.groupby("phase"):
    sg = np.where(g.side == "buy", 1, -1); e = sg * (g.real - g.base)
    print(ph, "hours", len(g), "hit", (e > 0).mean().round(3), "edge mean EUR/MWh vs base", e.mean().round(2), "median", e.median().round(2))
# optimal size: PnL per day by market size, and implied q* = edge/(2K)
g = R[R.day >= "2025-09-04"]; sg = np.where(g.side == "buy", 1, -1); e = (sg * (g.real - g.base)).mean()
k60 = K[K.day >= "2025-09-04"].K60.mean(); k60m = K[K.day >= "2025-09-04"].K60.median()
print(f"09-04..: edge {e:.2f} EUR/MWh, K60 mean {k60:.4f} median {k60m:.4f}, q*=edge/2K mean-K {e/(2*k60):.0f} MW, median-K {e/(2*k60m):.0f} MW")
# by |shat| bucket: edge and q*
g = g.dropna(subset=["shat"]).copy(); g["a"] = pd.qcut(g.shat.abs(), 4)
g["e"] = np.where(g.side == "buy", 1, -1) * (g.real - g.base)
print(g.groupby("a", observed=True).agg(n=("e", "size"), edge=("e", "mean"), hit=("e", lambda x: (x > 0).mean())).round(2))
