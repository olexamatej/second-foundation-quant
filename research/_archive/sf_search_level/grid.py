"""Proxy grid: q = sgn·min(60,|Ŝ'|/0.039), pnl = q·spread − 0.02q² (sf60_refit/vs_live.py sizing), complete days,
on hist (2023-07..2024-12, archive spreads; fast proxy, finalists re-scored on the engine) and live (2025-01..2026-02-07).
Selection = SEL (hist + live 25-01..07-30) only. OOS = live 07-31..10-31 and 11-01..latest."""
import sys, numpy as np, pandas as pd
from cands import P, D, ridge_level, to_hours

full = P.groupby("day").spread.transform("count") == 24
Q = P[full & (P.index >= "2023-07-01")].copy()
def pnl(S, sp):
    q = np.sign(S) * np.minimum(60, np.abs(S) / 0.039); return q * sp - 0.02 * q * q
base_d = pd.Series(pnl(Q.base.to_numpy(), Q.spread.to_numpy()), index=Q.index).groupby(Q.day).sum()

WIN = {"hist": ("2023-07-01", "2024-12-31"), "live-early": ("2025-01-01", "2025-07-30"),
       "SEL": None, "oos1 07-31..10-31": ("2025-07-31", "2025-10-31"), "oos2 11-01..": ("2025-11-01", "2026-12-31"),
       "live all": ("2025-01-01", "2026-12-31")}
def st(d):
    n = len(d); t = d.mean() / d.std() * np.sqrt(n) if d.std() > 0 else 0.0
    return d.sum() / 1e3, t, d.sort_values().iloc[:-5].sum() / 1e3
def evaluate(name, adj_h):
    a = pd.Series(adj_h, index=P.index).reindex(Q.index).to_numpy()
    d = pd.Series(pnl(Q.base.to_numpy() + a, Q.spread.to_numpy()), index=Q.index).groupby(Q.day).sum() - base_d
    r = {"cand": name, "|adj| mean": np.abs(a).mean()}
    for w, ab in WIN.items():
        x = d[(d.index < "2025-07-31")] if ab is None else d[ab[0]:ab[1]]
        r[f"{w} Δk"], r[f"{w} t"], r[f"{w} ex5"] = st(x)
    return r, d

def candidates():
    C = {}
    for W in (90, 180):
        for cap in (10, 15):
            for fs, tag in ((["wind", "netload"], "wn"), (["wind", "netload", "da_lag"], "wnda"), (["wind", "netload", "wkend"], "wnwe")):
                C[f"L_{tag}_w{W}_c{cap}"] = to_hours(P, ridge_level(D, "res", fs, W, cap=cap))
            for fs, tag in ((["nl_ev", "ramp"], "nlr"), (["nl_ev", "ramp", "wind_ev"], "nlrw")):
                C[f"E_{tag}_w{W}_c{cap}"] = to_hours(P, ridge_level(D, "res_ev", fs, W, cap=cap), range(16, 24))
    # trailing-mean variants (intercept on) for reference: evening only, capped (= per-block trailing bias, known to fail)
    C["E_int_nlr_w90_c5"] = to_hours(P, ridge_level(D, "res_ev", ["nl_ev", "ramp"], 90, cap=5, intercept=True), range(16, 24))
    for x in (2, 3, 4):
        C[f"ev{x}"] = x * (P.h.to_numpy() >= 17)
    C["ev3_16"] = 3 * (P.h.to_numpy() >= 16)
    C["tilt3"] = np.full(len(P), 3.0)
    return C

if __name__ == "__main__":
    R, DD = [], {}
    for k, v in candidates().items():
        r, d = evaluate(k, v); R.append(r); DD[k] = d
    T = pd.DataFrame(R).set_index("cand")
    pd.DataFrame(DD).to_parquet("/tmp/sfsl/grid_daily.parquet")
    pd.set_option("display.width", 300); pd.set_option("display.max_columns", 40)
    print("base proxy k/d:", {w: round(base_d[ab[0]:ab[1]].mean() / 1e3, 2) for w, ab in WIN.items() if ab})
    cols = [c for c in T.columns if c.endswith(" t")]
    print("\nt by window (sorted by SEL t):"); print(T[["|adj| mean"] + cols].sort_values("SEL t", ascending=False).round(2).to_string())
    print("\nΔk by window:"); print(T[[c for c in T.columns if c.endswith("Δk")]].round(0).to_string())
    print("\nex-top5 k:"); print(T[[c for c in T.columns if c.endswith("ex5")]].round(0).to_string())
    T.to_csv("grid.csv")
