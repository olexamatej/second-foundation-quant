"""Proxy sweep: Ŝ' = Ŝ + κ·dh_dev (D̂ minus its same-day mean; gate-legal). pos = clip(Ŝ'/2K, ±60). No impact."""
import numpy as np, pandas as pd
def run(df, lab):
    base = (df.pos * df.spread).groupby(df.day).sum()
    print(f"## {lab} base {base.sum()/1e3:+.0f}k")
    for k in (0.05, 0.1, 0.25, 0.5, 1.0):
        p = np.clip((df.s_hat + k * df.dh_dev) / 0.04, -60, 60)
        v = (p * df.spread).groupby(df.day).sum(); d = v - base
        t = d.mean() / d.std() * np.sqrt(len(d)); dt5 = d.sort_values().iloc[:-5].sum()
        m = d.groupby(d.index.str[:7]).sum()
        print(f"κ={k}: Δ {d.sum()/1e3:+.0f}k t {t:+.2f} ex-top5 {dt5/1e3:+.0f}k months+/- {(m>0).sum()}/{(m<0).sum()}")
H = pd.read_parquet("/tmp/a3/hist.parquet"); L = pd.read_parquet("/tmp/a3/live.parquet")
run(H, "hist"); run(L, "live 2025"); run(L[L.day < "2025-07"], "live H1"); run(L[L.day >= "2025-07"], "live Jul-Oct")
