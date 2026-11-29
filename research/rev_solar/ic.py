"""Book-free check: does w(h)*z_solar predict the realised spread in solar hours? Archive 2023-24 (history_frame) and
2025 live (rd caches via reclear.frame). Pooled OLS slope EUR/z of spread on w*z, day-clustered t. Also corr with wind/load jumps."""
import importlib.util, sys
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path("/home/dev/projects/personal/second-foundation-quant"); sys.path.insert(0, str(ROOT))
from bot import _v2_core as v2
Z = pd.read_parquet(ROOT / "data/rev_solar/zday.parquet"); Z.index = pd.to_datetime(Z.index, utc=True)
S = pd.read_parquet(ROOT / "data/rev_solar/signal.parquet")
h = v2.history_frame()[["spread_eur_mwh"]].rename(columns={"spread_eur_mwh": "spread"})
spec = importlib.util.spec_from_file_location("rc", ROOT / "research/rhat_mm_verify/reclear.py"); rc = importlib.util.module_from_spec(spec); spec.loader.exec_module(rc)
fr = rc.frame().set_index("delivery_utc")[["spread"]]
sp = pd.concat([h, fr]).groupby(level=0).last()
D = S[["w"]].join(sp, how="inner")
D["day"] = D.index.floor("D")
for c in Z.columns:
    D["x_" + c] = D.w * Z[c].reindex(D.day).to_numpy()
D = D[(D.w > 0) & D.spread.notna()]

def slope(d, col):
    x, y = d[col].to_numpy(), d.spread.to_numpy() - d.groupby("day").spread.transform("mean").to_numpy() * 0  # raw spread
    x = x - x.mean(); y = y - y.mean(); b = (x * y).sum() / (x * x).sum()
    e = y - b * x; g = pd.DataFrame({"s": x * e, "d": d.day.to_numpy()}).groupby("d").s.sum()
    se = np.sqrt((g ** 2).sum()) / (x * x).sum()
    return b, b / se
P = [("arch 2023", "2023-01-01", "2024-01-01"), ("arch 2024", "2024-01-01", "2025-01-01"), ("r1 2025-01..07-30", "2025-01-01", "2025-07-31"),
     ("R2a ..2026-03-31", "2025-07-31", "2026-04-01"), ("R2b ..2026-10-17", "2026-04-01", "2026-11-23")]
print("pooled slope of realised spread on w*z (EUR per z at w=1), day-clustered t; solar hours w>0")
for n, a, b_ in P:
    d = D[(D.index >= a) & (D.index < b_)]
    print(f"{n:20s} n_days {d.day.nunique():4d} " + "  ".join(f"{c}: {slope(d, 'x_' + c)[0]:+6.2f} (t{slope(d, 'x_' + c)[1]:+5.2f})" for c in Z.columns))

# correlation with live jumps (R2 days, base.parquet jz, load_f2 midnight jump)
B = pd.read_parquet("/tmp/audit2a9/h/base.parquet")
jz = B.groupby("day").jz.first()
L2 = fr.join(rc.frame().set_index("delivery_utc")[["load_forecaster_2"]])["load_forecaster_2"]
jl = {}
for d_ in jz.index:
    a = L2.get(pd.Timestamp(d_ + " 00:00", tz="UTC")); b = L2.get(pd.Timestamp(d_, tz="UTC") - pd.Timedelta(hours=1))
    jl[d_] = np.clip((a - b) / 1200, -4, 4) if a is not None and b is not None else np.nan
J = pd.DataFrame({"jz": jz, "jlz": pd.Series(jl)})
Zs = Z.copy(); Zs.index = Zs.index.strftime("%Y-%m-%d")
J = J.join(Zs, how="inner").dropna()
print(f"\ncorr with existing jumps, {len(J)} days {J.index.min()}..{J.index.max()}")
print(J.corr().round(3).loc[["mean", "best", "da", "l17"], ["jz", "jlz", "mean", "best"]])
# season of |z|
print("\nmonthly sd of z_mean (live):", Zs[Zs.index >= "2025-01-01"]["mean"].groupby(Zs[Zs.index >= "2025-01-01"].index.str[:7]).std().round(2).to_dict())
