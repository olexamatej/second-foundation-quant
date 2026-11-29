"""rev_provider addendum: per-provider revision informativeness extended to 2027-12-07 on the krejzac mirror.
Input: data/rev_provider/mirror/r3_0701_1207.csv (GET rounds/r3/analysis?format=csv), /tmp/rev_provider/{sig,resid}.parquet.
  .venv/bin/python -I research/rev_provider/diag_mirror.py > research/rev_provider/results_mirror.txt
"""
import json
import numpy as np, pandas as pd

ROOT = "/home/dev/projects/personal/second-foundation-quant/"
M = pd.read_csv(ROOT + "data/rev_provider/mirror/r3_0701_1207.csv")
M["t"] = pd.to_datetime(M.delivery_utc, utc=True)
M["day"] = M.t.dt.strftime("%Y-%m-%d"); M["h"] = M.t.dt.hour
for tech in ("wind", "load"):
    F = np.array([json.loads(x) if isinstance(x, str) else [np.nan] * 4 for x in M[f"forecasts.{tech}.forecasters_mw"]], float)
    for i in range(4):
        M[f"{tech}_{i+1}"] = F[:, i]
    M[f"{tech}_real"] = M[f"forecasts.{tech}.realised_mw"]
M["spread"] = M["market.spread_eur_mwh"]
M = M.set_index("t").sort_index()
days = sorted(M.day.unique())

def rev(tech, i, d):
    a = M[f"{tech}_{i}"].get(pd.Timestamp(d + " 00:00", tz="UTC"))
    b = M[f"{tech}_{i}"].get(pd.Timestamp(d, tz="UTC") - pd.Timedelta(hours=1))
    return np.nan if a is None or b is None else float(a - b)

se = {(tech, i): ((M[f"{tech}_{i}"] - M[f"{tech}_real"]) ** 2).groupby(M.day).mean() for tech in ("wind", "load") for i in range(1, 5)}
def w56(tech, d):
    D = pd.Timestamp(d); lo, hi = (D - pd.Timedelta(days=57)).strftime("%Y-%m-%d"), (D - pd.Timedelta(days=2)).strftime("%Y-%m-%d")
    m = []
    for i in range(1, 5):
        x = se[(tech, i)]; x = x[(x.index >= lo) & (x.index <= hi)].dropna()
        if len(x) < 7:
            return np.full(4, 0.25)
        m.append(x.mean())
    iv = 1 / np.asarray(m); return iv / iv.sum()

rows = []
for d in days[1:]:
    r = dict(day=d)
    for tech in ("wind", "load"):
        rv = np.array([rev(tech, i, d) for i in range(1, 5)])
        for i in range(4):
            r[f"{tech}_{i+1}"] = rv[i]
        r[f"{tech}_eq"] = rv.mean(); w = w56(tech, d); r[f"{tech}_w56"] = float(w @ rv)
        for i in range(4):
            r[f"{tech}_wt{i+1}"] = w[i]
    rows.append(r)
S = pd.DataFrame(rows).set_index("day")

# 1. vintage check vs the original run's signals
G = pd.read_parquet("/tmp/rev_provider/sig.parquet")
j = S.join(G, how="inner", rsuffix="_g")
print("=== 1. vintage check (mirror revision vs sig.parquet), overlap", len(j), "days", j.index.min(), "..", j.index.max())
for tech in ("wind", "load"):
    print(tech, "max abs diff MW:", round(max(float((j[f"{tech}_{i}"] - j[f"{tech}_rev{i}"]).abs().max()) for i in range(1, 5)), 3))

# 2. targets
res = pd.read_parquet("/tmp/rev_provider/resid.parquet"); res["e"] = res.rt - res.r_hat_ew
res = res.set_index("delivery_utc")
M = M.join(res[["e"]], how="left")
HR = {"wind": lambda h: (h < 6), "wind_eve": lambda h: (h >= 18), "load": lambda h: (h < 12)}
def tgt(col, hsel):
    x = M[hsel(M.h)]
    return x.groupby("day")[col].mean()
ERAS = [("F1 08-08..11-07", "2027-08-08", "2027-11-08"), ("F2 11-08..12-07", "2027-11-08", "2027-12-08"), ("F all", "2027-08-08", "2027-12-08")]
SIG = {"wind": ["wind_1", "wind_2", "wind_3", "wind_4", "wind_eq", "wind_w56"], "load": ["load_1", "load_2", "load_3", "load_4", "load_eq", "load_w56"]}
print("\n=== 2. corr(revision, target) by era; live signals: wind_eq, load_2")
for key, tech in (("wind", "wind"), ("wind_eve", "wind"), ("load", "load")):
    for tname, col in (("rt-Rhat", "e"), ("spread", "spread")):
        T = tgt(col, HR[key])
        print(f"\n-- {key} hours, target {tname}")
        print(f"{'signal':10s}" + "".join(f"{e[0]:>20s}" for e in ERAS))
        for s in SIG[tech]:
            out = []
            for _, a, b in ERAS:
                x = pd.concat([S[s], T], axis=1).dropna(); x = x[(x.index >= a) & (x.index < b)]
                out.append(f"{x.iloc[:, 0].corr(x.iloc[:, 1]):+.3f} (n{len(x):3d})" if len(x) > 10 else "        -")
            print(f"{s:10s}" + "".join(f"{o:>20s}" for o in out))
print("\n=== mean w56 weights by era")
for _, a, b in ERAS:
    x = S[(S.index >= a) & (S.index < b)]
    print(_, "wind", x[[f"wind_wt{i}" for i in range(1, 5)]].mean().round(3).tolist(), "load", x[[f"load_wt{i}" for i in range(1, 5)]].mean().round(3).tolist())
print("corr(wind_w56, wind_eq) F all:", round(S.loc["2027-08-08":, "wind_w56"].corr(S.loc["2027-08-08":, "wind_eq"]), 4))
