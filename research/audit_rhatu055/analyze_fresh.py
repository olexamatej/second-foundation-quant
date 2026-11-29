import numpy as np, pandas as pd
R = pd.read_parquet("/tmp/audit055/h2h_fresh.parquet")
B = pd.read_parquet("/tmp/audit055/h/base.parquet").set_index("t")
R = R.join(B[["team.pnl_eur"]], on="t")

def pnl(n, k, x=R):
    q, cp = x[n + "|q"], x[n + "|cp"]
    return (q * (x.rt - k * (q - x.q_own) - cp)).groupby(x.day).sum()

def st(x):
    x = x.dropna(); t = x.mean() / x.std() * np.sqrt(len(x)); ex5 = x.sort_values().iloc[:-5].mean()
    return f"n{len(x):3d} {x.mean():+7.0f} t{t:+5.2f} ex5{ex5:+7.0f} min{x.min()/1e3:+5.0f}k max{x.max()/1e3:+5.0f}k"

print("=== VALIDATION")
o = pnl("OWN", 0.02); a = R.groupby("day")["team.pnl_eur"].sum(); act = R.groupby("day").actual.first()
for nm, (lo, hi) in {"all": ("0", "9"), "R3 to 04-04": ("2026-11-23", "2027-04-05"), "04-05..06-30": ("2027-04-05", "2027-07-01"), "rhatu live 07-01..": ("2027-07-01", "9")}.items():
    sel = (o.index >= lo) & (o.index < hi)
    j = pd.concat([o[sel], a[sel], act[sel]], axis=1).dropna()
    print(f"OWN re-clear vs actual [{nm}] n{len(j)} corr(csv) {j.corr().iloc[0,1]:.4f} corr(pnl.jsonl) {j.corr().iloc[0,2]:.4f} mean re-clear {j.iloc[:,0].mean():+.0f} csv {j.iloc[:,1].mean():+.0f} log {j.iloc[:,2].mean():+.0f}")
x = R[(R.day >= "2027-06-18") & (R.day < "2027-07-01")]
own_net = x["OWN|nb"] - x["OWN|ns"]
print(f"8f4436b live days 06-18..06-30: q_live formula vs logged book net MW corr {np.corrcoef(own_net, x.qlive)[0,1]:.4f} mean|diff| {np.abs(own_net-x.qlive).mean():.2f} MW (mean|q| {x.qlive.abs().mean():.1f})")
x = R[R.day >= "2027-07-01"]
print(f"rhatu live days 07-01..: sim UNI.55 vs logged ladder: buy MW corr {np.corrcoef(x['UNI.55|nb'], x['OWN|nb'])[0,1]:.4f}, sell MW corr {np.corrcoef(x['UNI.55|ns'], x['OWN|ns'])[0,1]:.4f}, "
      f"top buy px corr {x[['UNI.55|pb','OWN|pb']].dropna().corr().iloc[0,1]:.4f} mean diff {(x['UNI.55|pb']-x['OWN|pb']).mean():+.2f}; re-cleared q corr {np.corrcoef(x['UNI.55|q'], x['OWN|q'])[0,1]:.4f}")
dd = pnl("UNI.55", .02, x) - pnl("OWN", .02, x)
print(f"   daily PnL sim UNI.55 − OWN re-clear on those days: mean {dd.mean():+.0f} sd {dd.std():.0f}")

P = [("R2a", "2025-07-31", "2026-04-01"), ("R2b", "2026-04-01", "2026-11-23"), ("R3a ..04-04", "2026-11-23", "2027-04-05"),
     ("R3b 04-05..07-30 OOS", "2027-04-05", "9999"), ("R3b 04-05..06-30", "2027-04-05", "2027-07-01"), ("R3 07-01.. live", "2027-07-01", "9999"),
     ("R3all", "2026-11-23", "9999"), ("ALL", "0", "9999")]
for k in (0.0087, 0.02, 0.028):
    print(f"\n=== k={k}  Δ/day vs CUR (8f4436b book), real cap (60 pre-R3, 180 R3)")
    base = pnl("CUR", k)
    print("CUR level   ", " | ".join(f"{p}: {base[(base.index>=a)&(base.index<b)].mean():+6.0f}" for p, a, b in P))
    for n in ("UNI.35", "UNI.55", "UNI.75", "UNI1.0", "MM0"):
        dd = pnl(n, k) - base
        print(n)
        for p, a, b in P:
            print(f"    {p:22s} {st(dd[(dd.index >= a) & (dd.index < b)])}")
    if k == 0.02:
        print("\n  -- pre-R3 days re-cleared at cap 180 (Matyáš-style)")
        x = R[R.day < "2026-11-23"]
        base180 = pnl("CUR@180", k, x)
        for n in ("UNI.35", "UNI.55", "UNI.75", "UNI1.0", "MM0"):
            dd = pnl(n + "@180", k, x) - base180
            print(f"    {n:7s} R2a {st(dd[dd.index < '2026-04-01'])} | R2b {st(dd[dd.index >= '2026-04-01'])}")
        print("    CUR@180 level", f"R2a {base180[base180.index<'2026-04-01'].mean():+.0f} R2b {base180[base180.index>='2026-04-01'].mean():+.0f}",
              "UNI.55@180 level", f"R2a {pnl('UNI.55@180',k,x)[lambda s:s.index<'2026-04-01'].mean():+.0f} R2b {pnl('UNI.55@180',k,x)[lambda s:s.index>='2026-04-01'].mean():+.0f}")

k = 0.02
print("\n=== hour blocks, k=0.02, mean Δ/day UNI.55 − CUR")
for p, a, b in P[2:5]:
    x = R[(R.day >= a) & (R.day < b)]
    print(f"{p:22s}", {blk: round((pnl("UNI.55", k, x[x.h.isin(hs)]) - pnl("CUR", k, x[x.h.isin(hs)])).mean()) for blk, hs in
                       (("00-05", range(6)), ("06-11", range(6, 12)), ("12-17", range(12, 18)), ("18-23", range(18, 24)))})
dd = pnl("UNI.55", k) - pnl("CUR", k)
r3 = dd[dd.index >= "2026-11-23"]
print("\n=== R3 top 8 / worst 8 days Δ UNI.55 − CUR (k 0.02)")
print(r3.sort_values().tail(8).round(0).to_string()); print(r3.sort_values().head(8).round(0).to_string())
print("\n=== monthly Δ UNI.55 − CUR, R3")
print(r3.groupby(r3.index.str[:7]).agg(["mean", "count", lambda s: s.mean() / s.std() * np.sqrt(len(s))]).round(2).to_string())
x = R[R.day >= "2026-11-23"]
print("\nmean |q| R3:", {n: round(x[n + "|q"].abs().mean(), 1) for n in ("CUR", "UNI.55", "OWN")})
