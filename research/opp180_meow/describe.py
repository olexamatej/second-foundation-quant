"""Meow descriptive decode: monthly PnL, corr, implied MW, regime split, per-day vs us."""
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]; D = ROOT / "data/opp180_meow"
tm = pd.read_parquet(D / "teams.parquet"); h = pd.read_parquet(D / "hourly.parquet")
P = tm.pivot_table(index="day", columns="team", values="pnl"); I = tm.pivot_table(index="day", columns="team", values="imp")
r3 = P.index[P.index >= "2026-11-23"]; P3 = P.loc[r3]
M, U = "Meow", "bahnaci.cz"
S = h.groupby("day").y.sum(); Sab = h.groupby("day").y.apply(lambda s: s.abs().sum())
df = pd.DataFrame({"meow": P3[M], "us": P3[U], "S": S, "Sabs": Sab, "imp": I[M].reindex(r3)}).dropna(subset=["meow","us","S"])
df["mon"] = df.index.str[:7]
print("r3 days", len(df), df.index.min(), df.index.max())
g = df.groupby("mon").agg(n=("meow", "size"), meow=("meow", "mean"), us=("us", "mean"),
    corr=("meow", lambda x: np.corrcoef(x, df.loc[x.index, "us"])[0, 1]),
    imp=("imp", "mean"), imp_abs=("imp", lambda x: x.abs().mean()))
print(g.round(0).to_string())
# full-buy beta and day-sum loading per month: meow = a*S + resid
for mon, x in df.groupby("mon"):
    b = np.polyfit(x.S, x.meow, 1)[0]
    print(mon, "beta on S (MW)", round(b, 1), " share pnl explained by day side", round(np.corrcoef(x.S, x.meow)[0, 1] ** 2, 2))
# regime split
reg = tm[(tm.team == M) & (tm.day >= "2026-11-23")].set_index("day").regime
df["regime"] = reg
for per, x in (("r3 all", df), ("Mar-Jun", df[df.index >= "2027-03-01"]), ("May-Jun", df[df.index >= "2027-05-01"])):
    print("\n==", per, len(x), "meow mean", round(x.meow.mean()), "t", round(x.meow.mean() / x.meow.std() * np.sqrt(len(x)), 2),
          "us mean", round(x.us.mean()))
    print(x.groupby("regime").agg(n=("meow", "size"), meow=("meow", "mean"), us=("us", "mean")).round(0).to_string())
# rank of Meow among teams May-Jun
mj = P3[P3.index >= "2027-05-01"].mean().sort_values(ascending=False); print("\nMay-Jun mean/day\n", mj.head(10).round(0))
