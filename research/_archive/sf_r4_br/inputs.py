"""Check 2+3: monthly distributions/missingness of inputs; imbalance vs DA view; structural mapping of spread on realised
imbalances (and DA/realised separately) per period. History 2023-24 vs live 2025 periods."""
import numpy as np, pandas as pd
pd.set_option("display.width", 250)
f = pd.read_parquet("out/frame.parquet")
f = f[f.index < "2026-02-18"]
f["e_solar"] = (f.solar_mw - f.solar_da) / 1e3; f["e_wind"] = (f.wind_mw - f.wind_da) / 1e3
f["e_load"] = (f.demand_mw - f.load_da) / 1e3; f["e_th"] = (f.thermal_available_mw - f.thermal_announced_mw) / 1e3
f["m"] = f.index.strftime("%Y-%m")
num = [c for c in f.columns if c not in ("src", "m")]
g = f.groupby("m")
print("== monthly means (selected) ==")
sel = ["day_ahead_price_eur_mwh", "realised_price_eur_mwh", "spread_eur_mwh", "day_ahead_volume_mw", "load_da", "demand_mw", "wind_da", "wind_mw", "solar_da", "solar_mw",
       "wind_installed_mw", "solar_installed_mw", "thermal_announced_mw", "thermal_available_mw", "e_solar", "e_wind", "e_load", "e_th"]
print(g[sel].mean().round(1).loc["2024-07":].to_string())
print("== monthly sd ==")
print(g[["spread_eur_mwh", "day_ahead_price_eur_mwh", "realised_price_eur_mwh", "e_solar", "e_wind", "e_load", "e_th"]].std().round(2).loc["2024-07":].to_string())
print("== missing fraction by month (any col with >0) ==")
miss = g[num].apply(lambda x: x.isna().mean()); miss = miss.loc[:, (miss > 0).any()]
print(miss.loc["2024-10":].round(3).to_string())
# provider dispersion: each provider minus blend, monthly sd/mean
print("== provider - DA blend, monthly mean (GW) ==")
for t in ["wind", "solar", "load"]:
    x = pd.DataFrame({p: (f[f"{t}_forecaster_{p}"] - f[f"{t}_da"]) / 1e3 for p in range(1, 5)}); x["m"] = f.m
    print(t); print(x.groupby("m").mean().round(2).loc["2024-07":].T.to_string())
# periods
P = {"hist23": ("2023-01-01", "2023-12-31"), "hist24": ("2024-01-01", "2024-12-31"), "25Jan-Jun": ("2025-01-01", "2025-06-30"),
     "25Jul1-30": ("2025-07-01", "2025-07-30"), "60a": ("2025-07-31", "2025-10-31"), "60b": ("2025-11-01", "2026-01-25"), "H13": ("2026-01-26", "2026-02-17")}
print("== mapping: y ~ 1 + e_solar + e_wind + e_load + e_th (OLS) ==")
rows = []
for nm, (a, b) in P.items():
    s = f.loc[a:b].dropna(subset=["spread_eur_mwh", "e_solar", "e_wind", "e_load", "e_th"])
    X = np.column_stack([np.ones(len(s)), s[["e_solar", "e_wind", "e_load", "e_th"]].to_numpy()])
    for tgt in ["spread_eur_mwh", "realised_price_eur_mwh", "day_ahead_price_eur_mwh"]:
        y = s[tgt].to_numpy(); c, *_ = np.linalg.lstsq(X, y, rcond=None); r2 = 1 - ((y - X @ c) ** 2).sum() / ((y - y.mean()) ** 2).sum()
        rows.append(dict(per=nm, tgt=tgt[:8], n=len(s), c0=c[0], solar=c[1], wind=c[2], load=c[3], th=c[4], R2=r2, resid_sd=(y - X @ c).std()))
print(pd.DataFrame(rows).round(2).to_string(index=False))
# rolling monthly mapping coefficients + R2 for spread
print("== monthly mapping coefficients for spread ==")
rows = []
for m, s in f.dropna(subset=["spread_eur_mwh", "e_th"]).groupby("m"):
    X = np.column_stack([np.ones(len(s)), s[["e_solar", "e_wind", "e_load", "e_th"]].to_numpy()]); y = s.spread_eur_mwh.to_numpy()
    c, *_ = np.linalg.lstsq(X, y, rcond=None); r2 = 1 - ((y - X @ c) ** 2).sum() / ((y - y.mean()) ** 2).sum()
    rows.append(dict(m=m, c0=c[0], solar=c[1], wind=c[2], load=c[3], th=c[4], R2=r2, rsd=(y - X @ c).std()))
print(pd.DataFrame(rows).round(2).set_index("m").loc["2024-01":].to_string())
