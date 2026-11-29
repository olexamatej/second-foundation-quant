"""Check 3: does the realised-spread mapping residual (spread minus history-fitted function of REALISED imbalances) depend on
teams' aggregate DA position (decoded net, sf_r4_cr hours.parquet) or xcap = demand@cap − load forecast?"""
import numpy as np, pandas as pd
f = pd.read_parquet("out/frame.parquet")
f["e_solar"] = (f.solar_mw - f.solar_da) / 1e3; f["e_wind"] = (f.wind_mw - f.wind_da) / 1e3
f["e_load"] = (f.demand_mw - f.load_da) / 1e3; f["e_th"] = (f.thermal_available_mw - f.thermal_announced_mw) / 1e3
E = ["e_solar", "e_wind", "e_load", "e_th"]
h = f.loc["2023-01-01":"2024-12-31"].dropna(subset=["spread_eur_mwh"] + E)
X = lambda s: np.column_stack([np.ones(len(s)), s[E].to_numpy()])
c, *_ = np.linalg.lstsq(X(h), h.spread_eur_mwh.to_numpy(), rcond=None)
f = f.dropna(subset=E + ["spread_eur_mwh"])
f["res"] = f.spread_eur_mwh - X(f) @ c
print("hist coefs", c.round(2))
f["m"] = f.index.strftime("%Y-%m")
print("monthly mean/sd of mapping residual (hist coefs):"); print(f.groupby("m").res.agg(["mean", "std"]).round(1).loc["2024-07":].T.to_string())
cr = pd.read_parquet("../sf_r4_cr/out/hours.parquet")
cr["delivery_utc"] = pd.to_datetime(cr.day).dt.tz_localize("UTC") + pd.to_timedelta(cr.hour, "h")
cr = cr.set_index("delivery_utc").join(f[["res", "spread_eur_mwh", "day_ahead_price_eur_mwh"] + E])
cr["xcap"] = cr.d_cap - cr.load_fc
cr["ph"] = np.where(cr.index < "2025-07-31", "20MW", np.where(cr.index < "2025-11-01", "60a", np.where(cr.index < "2026-01-26", "60b", "H13")))
def ols(y, Xs):
    Xm = np.column_stack([np.ones(len(y))] + Xs); b, *_ = np.linalg.lstsq(Xm, y, rcond=None); r = y - Xm @ b
    cov = np.linalg.inv(Xm.T @ Xm) * r.var(); return b, b / np.sqrt(np.diag(cov)), 1 - r.var() / y.var()
print("\nres ~ net (MW, teams total) and ~ xcap; hourly; t naive (hours) and day-clustered approx via day means")
for ph, s in cr.dropna(subset=["res", "net"]).groupby("ph"):
    b, t, r2 = ols(s.res.to_numpy(), [s.net.to_numpy()])
    b2, t2, r22 = ols(s.res.to_numpy(), [s.xcap.to_numpy()])
    g = s.groupby("day")[["res", "net", "xcap"]].mean()
    bd, td, r2d = ols(g.res.to_numpy(), [g.net.to_numpy()])
    bx, tx, r2x = ols(g.res.to_numpy(), [g.xcap.to_numpy()])
    print(f"{ph}: n={len(s)} sd_res={s.res.std():.1f} sd_net={s.net.std():.0f} | hour b_net={b[1]*1e3:.1f}€/GW t={t[1]:.1f} R2={r2:.3f} | b_xcap={b2[1]*1e3:.1f} t={t2[1]:.1f} R2={r22:.3f}"
          f" | day b_net={bd[1]*1e3:.1f} t={td[1]:.1f} R2={r2d:.3f} b_xcap={bx[1]*1e3:.1f} t={tx[1]:.1f} R2={r2x:.3f}")
# DA effect: DA residual vs net (DA ~ load_fc hour FE is weak; use within-day demeaned)
print("\nwithin-day: res_dm ~ net_dm, DA_dm ~ net_dm (controls load_fc_dm)")
for ph, s in cr.dropna(subset=["res", "net"]).groupby("ph"):
    dm = lambda c: (s[c] - s.groupby("day")[c].transform("mean")).to_numpy()
    b, t, r2 = ols(dm("res"), [dm("net")]); bd, td, _ = ols(dm("day_ahead_price_eur_mwh"), [dm("net"), dm("load_fc")])
    print(f"{ph}: res b={b[1]*1e3:.1f}€/GW t={t[1]:.1f} R2={r2:.3f} | DA b={bd[1]*1e3:.1f}€/GW t={td[1]:.1f}")
# is residual autocorrelated within day more at 60MW (a day-level shock)?
print("\nresidual variance decomposition: day-mean var vs within-day var")
for nm, (a, b_) in {"hist": ("2023-01-01", "2024-12-31"), "25H1": ("2025-01-01", "2025-06-30"), "Jul": ("2025-07-01", "2025-07-30"), "60a": ("2025-07-31", "2025-10-31"), "60b": ("2025-11-01", "2026-01-25"), "H13": ("2026-01-26", "2026-02-17")}.items():
    s = f.loc[a:b_]; d = s.index.floor("D"); dmn = s.res.groupby(d).transform("mean")
    hr = s.groupby(s.index.hour).res.mean()
    print(f"{nm}: total sd {s.res.std():.1f}, day-mean sd {dmn.groupby(d).first().std():.1f}, within sd {(s.res-dmn).std():.1f}, hour-profile range {hr.min():.1f}..{hr.max():.1f}")
# extreme residuals: is it fat tails?
print("\nresid quantiles by phase")
f["ph"] = np.where(f.index < "2025-01-01", "hist", np.where(f.index < "2025-07-31", "25pre", np.where(f.index < "2026-01-26", "60", "H13")))
print(f.groupby("ph").res.quantile([.01, .05, .25, .5, .75, .95, .99]).unstack().round(1))
f[["res"]].to_parquet("out/res.parquet")
