"""Adaptive lean: does the trailing mean daily spread (D−2..D−N, gate-known) predict day D's mean spread?
History 2023-07..2024-12 and live 20 / 60 MW. PnL of a pure lean = sign(trailing)·daily mean spread (EUR/MWh/h)."""
import glob, numpy as np, pandas as pd
from load import hours
h = pd.concat(pd.read_parquet(f, columns=["delivery_utc", "spread_eur_mwh"]) for f in sorted(glob.glob("../../data/history/*/prices_hourly/*.parquet")))
h["day"] = pd.to_datetime(h.delivery_utc, utc=True).dt.normalize(); hist = h.groupby("day").spread_eur_mwh.mean()
L = hours(); L["d"] = L.t.dt.normalize(); live = L.groupby("d").s.mean()
for name, s, lo, hi in (("history", hist, "2023-07-01", "2025-01-01"), ("live20", live, "2025-01-01", "2025-07-31"), ("live60", live, "2025-07-31", "2026-03-02")):
    s = s.asfreq("D")
    out = []
    for n in (10, 30, 60):
        tr = s.shift(2).rolling(n, min_periods=n // 2).mean()
        m = (s.index >= pd.Timestamp(lo, tz="UTC")) & (s.index < pd.Timestamp(hi, tz="UTC")) & tr.notna() & s.notna()
        g = np.sign(tr[m]) * s[m]
        out.append(f"N={n}: corr {tr[m].corr(s[m]):+.2f} lean mean {g.mean():+.2f} t {g.mean() / g.std() * np.sqrt(len(g)):+.1f}")
    print(f"{name:8s}", " | ".join(out))
