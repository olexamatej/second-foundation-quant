"""Round 2: re-measure the one-sided SELL-day leak on all r3 (2026-11-23..2027-12-09) + leg anatomy on logged net.

Our PnL = mirror team.pnl_eur (realised, own impact included). Team PnL / implied MW = krejzac days.
Side right on one-sided days: us sign(sum_h q_us) vs label; Els/Meow sign(implied_avg_mw) (krejzac sign convention:
+ = positioned for buy). Legs (intended, linear q_leg*y): shape 2*shape14 (06-23), jump 80*z*w(h) (06-23) and 40*z
(00-05), rest = logged net - shape - jump (= S ladder + R_hat MM centre + execution).
  .venv/bin/python -I research/sell_anatomy/leak2.py > research/sell_anatomy/out_leak2.txt
"""
import numpy as np, pandas as pd

m = pd.read_parquet("/tmp/sell_anat2/hours.parquet")
D = pd.read_parquet("/tmp/sell_anat2/days.parquet")
m = m[m.t >= pd.Timestamp("2026-11-23", tz="UTC")].copy()
day = m.h >= 6
m["qsh"] = np.where(day, 2.0 * m.sh, 0.0)
m["qj"] = np.where(day, 80.0 * m.z.fillna(0) * m.jw, 40.0 * m.z.fillna(0))
m["qrest"] = m.q_us - m.qsh - m.qj
for k in ("q_us", "qsh", "qj", "qrest"):
    m["p_" + k] = m[k] * m.y
g = m.groupby("day")
A = pd.DataFrame({k: g[k].sum() for k in ("pnl_us", "p_q_us", "p_qsh", "p_qj", "p_qrest")})
A["qbar"], A["qsh_m"], A["qj_m"], A["qr_m"] = g.q_us.mean(), g.qsh.mean(), g.qj.mean(), g.qrest.mean()
A["sbar"] = m[day].groupby("day").S.mean()
A = D.join(A, how="inner")
A = A[A.index <= "2027-12-09"]
mo = pd.to_datetime(A.index).to_period("M")


def tstat(x):
    x = pd.Series(x).dropna().astype(float)
    return x.mean() / x.std(ddof=1) * np.sqrt(len(x)) if len(x) > 2 else np.nan


W = [("r3 all 11-23..12-09", "2026-11-23", "2027-12-09"), ("Nov-Apr 11-23..04-04", "2026-11-23", "2027-04-04"),
     ("May-Jun (task window)", "2027-05-01", "2027-06-30"), ("Apr05-Jun30", "2027-04-05", "2027-06-30"),
     ("Jul-Sep22 (OOS 1)", "2027-07-01", "2027-09-22"), ("Sep23-Dec09 (OOS 2, fresh)", "2027-09-23", "2027-12-09"),
     ("OOS 07-01..12-09", "2027-07-01", "2027-12-09")]
print("== SELL-day leak, EUR/day (n sell days); us = mirror team.pnl_eur; side-right share on sell days / on all one-sided days")
print(f"{'window':28s} {'n':>3s} {'us':>8s} {'t':>5s} {'Els':>8s} {'Meow':>8s} | short%: us Els Meow | 1-sided hit: us Els Meow | mixed us  buy us")
for nm, a, b in W:
    x = A[(A.index >= a) & (A.index <= b)]
    s = x[x.lab == "sell"]; o = x[x.lab != "mixed"]
    sg = np.where(o.lab == "buy", 1, -1)
    hit = lambda v: np.mean(np.sign(v.astype(float)) == sg)
    print(f"{nm:28s} {len(s):3d} {s.pnl_us.mean():+8.0f} {tstat(s.pnl_us):+5.2f} {s.els.astype(float).mean():+8.0f} "
          f"{s.meow.astype(float).mean():+8.0f} | {np.mean(s.qbar < 0):.2f} {np.mean(s.els_mw.astype(float) < 0):.2f} "
          f"{np.mean(s.meow_mw.astype(float) < 0):.2f} | {hit(o.qbar):.2f} {hit(o.els_mw):.2f} {hit(o.meow_mw):.2f} | "
          f"{x[x.lab == 'mixed'].pnl_us.mean():+7.0f} {x[x.lab == 'buy'].pnl_us.mean():+7.0f}")
print("\ncheck: mirror pnl vs krejzac us pnl, max |d| per day:", float((A.pnl_us - A.us_k.astype(float)).abs().max()))
print("leak as share: sell-day total / all-day total (us), r3:", round(A[A.lab == 'sell'].pnl_us.sum() / 1e6, 2), "M of",
      round(A.pnl_us.sum() / 1e6, 2), "M")

print("\n== by month, sell days: n, us EUR/d, Els, Meow, our mean net MW, share long")
for p, x in A[A.lab == "sell"].groupby(mo[A.lab == "sell"]):
    print(f"  {p}: n{len(x):2d} us {x.pnl_us.mean():+8.0f} Els {x.els.astype(float).mean():+8.0f} Meow "
          f"{x.meow.astype(float).mean():+8.0f} qbar {x.qbar.mean():+6.1f} long {np.mean(x.qbar > 0):.2f}")

print("\n== leg anatomy on SELL days (linear q_leg*y, EUR/day; mean MW in brackets)")
print(f"{'window':28s} {'n':>3s} {'net':>8s} {'shape':>16s} {'jump':>16s} {'rest(S+MM)':>16s} {'sbar':>6s}")
for nm, a, b in W:
    s = A[(A.index >= a) & (A.index <= b) & (A.lab == "sell")]
    o = A[(A.index >= a) & (A.index <= b) & (A.lab == "buy")]
    for lab, x in (("sell", s), ("buy", o)):
        print(f"{nm[:22]:22s} {lab:5s} {len(x):3d} {x.p_q_us.mean():+8.0f} {x.p_qsh.mean():+8.0f} ({x.qsh_m.mean():+5.1f}) "
              f"{x.p_qj.mean():+8.0f} ({x.qj_m.mean():+5.1f}) {x.p_qrest.mean():+8.0f} ({x.qr_m.mean():+5.1f}) {x.sbar.mean():+6.2f}")

# realised drivers vs gate (r3 sell days): krejzac components = ex post implied spread per tech
m["fd_w"] = -0.0191 * (m.wind_m - m.wind_dav)      # gate provider-mean deviation as implied spread (sign of c_wind)
m["fd_s"] = -0.0195 * (m.solar_m - m.solar_dav)
m["fd_l"] = 0.0211 * (m.load_m - m.load_dav)
G = m.groupby("day")[["wind_imp", "solar_imp", "load_imp", "th_imp", "y", "fd_w", "fd_s", "fd_l"]].mean()
G = G.join(A[["lab"]], how="inner")
G["resid"] = G.y - G.wind_imp - G.solar_imp - G.load_imp - G.th_imp
print("\n== realised driver means (EUR/MWh, 24h) by label, r3; gate fd = provider mean - DA view as implied spread")
print(G.groupby("lab")[["y", "wind_imp", "solar_imp", "load_imp", "th_imp", "resid", "fd_w", "fd_s", "fd_l"]].mean().round(2).to_string())
for k, f in (("wind_imp", "fd_w"), ("solar_imp", "fd_s"), ("load_imp", "fd_l")):
    print(f"  corr(realised {k}, gate {f}) day level r3: {G[k].corr(G[f]):+.2f}")
dm = m[m.h.between(0, 23)].groupby("day").dom.agg(lambda s: s.value_counts().index[0])
print("  dominant driver on r3 sell days:", dm.reindex(G.index[G.lab == "sell"]).value_counts(normalize=True).round(2).to_dict())
A.to_parquet("/tmp/sell_anat2/leak_days.parquet")
