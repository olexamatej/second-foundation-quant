"""Candidate table + tiers (PREREG.md). Live t uses the re-clear where curves exist (primary); proxy reported too."""
import numpy as np, pandas as pd
E = pd.read_parquet("/tmp/sf_wind_gap_engine.parquet"); L = pd.read_parquet("/tmp/sf_wind_gap_live.parquet")
L = L[L.wfeat]


def st(d):
    d = d.dropna()
    if len(d) < 3:
        return dict(n=len(d), sum=np.nan, t=np.nan, ex5=np.nan)
    return dict(n=len(d), sum=d.sum() / 1e3, t=d.mean() / d.std() * np.sqrt(len(d)), ex5=d.sort_values().iloc[:-5].sum() / 1e3)


print(f"live days {len(L)} ({L.day.min()}..{L.day.max()}), with curves {L.base_rc.notna().sum()}")
print(f"live base proxy {L.base_proxy.sum()/1e3:.0f}k, base reclear {L.base_rc.sum()/1e3:.0f}k")
WIN = {"L25H1 01-10..06-30": ("2025-01-10", "2025-06-30"), "L25H2 07-01..12-31": ("2025-07-01", "2025-12-31"),
       "L26 01-01..05-31": ("2026-01-01", "2026-05-31"), "NEW 06-01..07-16": ("2026-06-01", "2026-07-16")}
rows = []
for v in ["W1", "W2", "W3", "W4", "W5"]:
    h = st(E[v] - E.base); rc = st(L[f"{v}_rc"] - L.base_rc); px = st(L[f"{v}_proxy"] - L.base_proxy)
    z = (h["t"] + rc["t"]) / np.sqrt(2)
    sub = {}
    for k, (a, b) in WIN.items():
        g = L[(L.day >= a) & (L.day <= b)]
        sub[k] = st(g[f"{v}_rc"] - g.base_rc)
    tierA = h["t"] >= 2 and rc["sum"] >= 0 and h["ex5"] > 0 and rc["ex5"] > 0
    tierB = np.sign(h["t"]) == np.sign(rc["t"]) and z >= 2 and min(s["sum"] for s in sub.values()) > -0.5 * abs(rc["sum"])
    rows.append(dict(v=v, hist=f"{h['sum']:+.0f}k t{h['t']:+.2f} ex5 {h['ex5']:+.0f}k",
                     live_rc=f"{rc['sum']:+.0f}k t{rc['t']:+.2f} ex5 {rc['ex5']:+.0f}k (n{rc['n']})",
                     live_proxy=f"{px['sum']:+.0f}k t{px['t']:+.2f}",
                     **{k: f"{s['sum']:+.0f}k t{s['t']:+.2f}" for k, s in sub.items()},
                     z=round(z, 2), A=tierA, B=tierB))
pd.set_option("display.width", 300); pd.set_option("display.max_columns", 20); pd.set_option("display.max_colwidth", 40)
T = pd.DataFrame(rows).set_index("v"); print(T.to_string())
# wind-day attribution on clean krejzac days: does any candidate help where the loss is?
D = pd.read_parquet("/tmp/sf_wind_gap_D.parquet")
import sys; sys.path.insert(0, "research/sf_wind_gap")
from load import contaminated
Hh = pd.read_parquet("/tmp/sf_wind_gap_H.parquet"); bad = contaminated(Hh)
M = L.merge(D[["day", "driver", "regime"]], on="day")
M = M[~M.day.isin(bad)]
print("\nΔ re-clear by realised driver/regime (LOCATION only, k€; clean days):")
for v in ["W1", "W2", "W3", "W4", "W5"]:
    g = M.assign(d=M[f"{v}_rc"] - M.base_rc).groupby(["driver", "regime"]).d.sum() / 1e3
    print(v, "wind/one_sided_sell %+.0f  wind/mixed %+.0f  wind/one_sided_buy %+.0f  non-wind %+.0f" % (
        g.get(("wind", "one_sided_sell"), 0), g.get(("wind", "mixed"), 0), g.get(("wind", "one_sided_buy"), 0),
        g.drop("wind", level=0, errors="ignore").sum()))
