import numpy as np, pandas as pd
R = pd.read_parquet("/tmp/audit2a9/h2h.parquet")
k = 0.02
def pnl(n, x=R, k=k):
    q, cp = x[n + "|q"], x[n + "|cp"]
    return (q * (x.rt - k * (q - x.q_own) - cp)).groupby(x.day).sum()
def st(x):
    x = x.dropna(); t = x.mean() / x.std() * np.sqrt(len(x)); ex5 = x.sort_values().iloc[:-5].mean()
    return f"n{len(x):3d} {x.mean():+7.0f} t{t:+5.2f} ex5{ex5:+7.0f}"
def dd_(s): c = s.cumsum(); return (c - c.cummax()).min()

print("=== VALIDATION: OWN re-clear vs actual daily PnL")
o = pnl("OWN"); act = R.groupby("day").actual.first(); j = pd.concat([o, act], axis=1)
print(f"n{len(j)} corr {j.corr().iloc[0,1]:.4f} mean {j.iloc[:,0].mean():+.0f} vs {j.iloc[:,1].mean():+.0f}")
L = pd.read_parquet("/tmp/audit2a9/lad.parquet")
if len(L):
    print(f"ladder sim NEW vs live 2a9c2b4 book ({L.day.nunique()} d, {L.day.min()}..{L.day.max()}): buy MW corr {np.corrcoef(L.sim_nb, L.own_nb)[0,1]:.4f}, "
          f"best buy px corr {L[['sim_pb','own_pb']].dropna().corr().iloc[0,1]:.4f} mean diff {(L.sim_pb-L.own_pb).mean():+.2f}, "
          f"best sell px corr {L[['sim_ps','own_ps']].dropna().corr().iloc[0,1]:.4f} mean diff {(L.sim_ps-L.own_ps).mean():+.2f}")

pre, r3 = R[R.day < "2026-11-23"], R[R.day >= "2026-11-23"]
def series(n, cap180):
    return pd.concat([pnl(n + ("@180" if cap180 else ""), pre), pnl(n, r3)])

P = [("R2a", "2025-07-31", "2026-04-01"), ("R2b", "2026-04-01", "2026-11-23"), ("R3 ..08-07 (his)", "2026-11-23", "2027-08-08"),
     ("R3 H1 ..03-31", "2026-11-23", "2027-04-01"), ("R3 H2 04-01..08-07", "2027-04-01", "2027-08-08"),
     ("OOS 08-08..", "2027-08-08", "9999"), ("ALL ..08-07", "0", "2027-08-08"), ("ALL", "0", "9999")]
for cap180 in (True, False):
    print(f"\n=== {'Matyáš-style: pre-R3 at cap 180' if cap180 else 'REAL caps: pre-R3 at 60 MW'}  (k {k})")
    lv = {n: series(n, cap180) for n in ("CUR", "U55", "NEW")}
    for p, a, b in P:
        sel = lambda s: s[(s.index >= a) & (s.index < b)]
        print(f"{p:20s} level CUR {sel(lv['CUR']).mean():+7.0f} U55 {sel(lv['U55']).mean():+7.0f} NEW {sel(lv['NEW']).mean():+7.0f} | "
              f"NEW−U55 {st(sel(lv['NEW']-lv['U55']))} | U55−CUR {st(sel(lv['U55']-lv['CUR']))} | NEW−CUR {st(sel(lv['NEW']-lv['CUR']))}")

print("\n=== k sensitivity, NEW−U55 R3 ..08-07 / OOS")
for kk in (0.0087, 0.02, 0.028):
    d = pnl("NEW", r3, kk) - pnl("U55", r3, kk)
    print(kk, "R3", st(d[d.index < "2027-08-08"]), "| OOS", st(d[d.index >= "2027-08-08"]))

print("\n=== leave-one-feature-out (R3, real cap): Δ(NEW − variant) = contribution of that feature")
for n in ("NEW-ew", "NEW-ne", "NEW-load", "NEW-lad", "NEW-a55"):
    d = pnl("NEW", r3) - pnl(n, r3)
    print(f"{n:9s} R3..08-07 {st(d[d.index < '2027-08-08'])} | H1 {st(d[d.index < '2027-04-01'])} | H2 {st(d[(d.index >= '2027-04-01') & (d.index < '2027-08-08')])} | OOS {st(d[d.index >= '2027-08-08'])}")
print("  same on R2 at cap 180 (Matyáš-style) / real cap 60:")
for n in ("NEW-ew", "NEW-ne", "NEW-load", "NEW-lad", "NEW-a55"):
    d1 = pnl("NEW@180", pre) - pnl(n + "@180", pre); d2 = pnl("NEW", pre) - pnl(n, pre)
    print(f"{n:9s} R2@180 {st(d1)} | R2@60 {st(d2)}")

print("\n=== RISK (R3, real cap)")
for n in ("CUR", "U55", "NEW"):
    for p, a, b in (("R3 ..08-07", "2026-11-23", "2027-08-08"), ("OOS 08-08..", "2027-08-08", "9999"), ("07-01..", "2027-07-01", "9999")):
        s = pnl(n, r3); s = s[(s.index >= a) & (s.index < b)]
        x = r3[(r3.day >= a) & (r3.day < b)]
        print(f"{n:4s} {p:12s} mean {s.mean():+7.0f} sd {s.std():6.0f} maxDD {dd_(s)/1e3:5.0f}k worst {s.min()/1e3:5.0f}k q05 {s.quantile(.05)/1e3:5.0f}k mean|q| {x[n+'|q'].abs().mean():5.1f} MW")
x = r3[r3.day >= "2027-07-01"]
print("\nmean|q| OWN (actual) 07-01..:", round(x["OWN|q"].abs().mean(), 1))
d = pnl("NEW", r3) - pnl("U55", r3)
print("\nmonthly NEW−U55 R3:"); print(d.groupby(d.index.str[:7]).agg(["mean", "count"]).round(0).T.to_string())
print("\nworst/best 5 days NEW−U55:", d.sort_values().head(5).round(0).to_dict(), d.sort_values().tail(5).round(0).to_dict())
# size-risk check: does daily |PnL| scale with |q|? regress NEW−U55 daily on size gap
sz = (r3["NEW|q"].abs() - r3["U55|q"].abs()).groupby(r3.day).mean()
print("corr(daily size gap NEW−U55, daily Δ):", round(np.corrcoef(sz.loc[d.index], d)[0, 1], 3),
      "| sd ratio NEW/U55 R3:", round(pnl("NEW", r3).std() / pnl("U55", r3).std(), 2))
