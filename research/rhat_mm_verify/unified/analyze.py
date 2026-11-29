import numpy as np, pandas as pd
R = pd.read_parquet("/tmp/sf_mm/h2h3.parquet")
B = pd.read_parquet("/tmp/sf_r3x/fresh/h/base.parquet").set_index("t")
R = R.join(B[["team.pnl_eur"]], on="t")
names = [c[:-2] for c in R.columns if c.endswith("|q")]

def pnl(n, k, x=R):
    q, cp = x[n + "|q"], x[n + "|cp"]
    return (q * (x.rt - k * (q - x.q_own) - cp)).groupby(x.day).sum()

# validation: OWN re-clear vs actual team pnl (k irrelevant since q≈q_own)
a = R.groupby("day")["team.pnl_eur"].sum(); o = pnl("OWN", 0.02)
j = pd.concat([a, o], axis=1).dropna(); print("OWN vs actual daily corr", j.corr().iloc[0, 1].round(4), "mean", j.mean().round(0).tolist())
print("OWN q vs q_own corr", np.corrcoef(R["OWN|q"], R.q_own)[0, 1].round(4))
print("CUR q vs qlive corr", np.corrcoef(R["CUR|q"], R.qlive)[0, 1].round(4))

def st(x):
    x = x.dropna(); t = x.mean() / x.std() * np.sqrt(len(x)); ex5 = x.sort_values().iloc[:-5].mean()
    return f"n{len(x):3d} {x.mean():+7.0f} t{t:+5.2f} ex5{ex5:+6.0f} min{x.min()/1e3:+5.0f}k"

P = [("R2a", "2025-01-01", "2026-04-01"), ("R2b", "2026-04-01", "2026-11-23"), ("R3", "2026-11-23", "2027-02-15"),
     ("R3late", "2027-02-15", "9999"), ("R3all", "2026-11-23", "9999")]
for k in (0.0105, 0.02, 0.028):
    print(f"\n=== k={k}   Δ vs CUR (8f4436b book)")
    base = pnl("CUR", k)
    print(f"{'CUR level':12s}", " | ".join(f"{p}: {base[(base.index>=a)&(base.index<b)].mean():+6.0f}" for p, a, b in P))
    for n in names:
        if n in ("CUR", "OWN"):
            continue
        dd = pnl(n, k) - base
        zs = []
        row = f"{n:12s}"
        for p, a, b in P:
            x = dd[(dd.index >= a) & (dd.index < b)]
            row += f" | {p}: {st(x)}"
        print(row)

print("\n=== by hour block, R3all, k=0.02, mean Δ/day vs CUR")
x = R[R.day >= "2026-11-23"]
for n in ("UNI.55", "MM0", "HALF.55"):
    print(n, {blk: round((pnl(n, .02, x[x.h.isin(hs)]) - pnl("CUR", .02, x[x.h.isin(hs)])).mean()) for blk, hs in
              (("00-05", range(6)), ("06-11", range(6, 12)), ("12-17", range(12, 18)), ("18-23", range(18, 24)))})
print("\nmean |q| R3all:", {n: round(x[n + "|q"].abs().mean(), 1) for n in ("CUR", "UNI.55", "MM0", "HALF.55")})
print("corr q UNI.55 vs CUR R3:", np.corrcoef(x["UNI.55|q"], x["CUR|q"])[0, 1].round(3))
