"""Stats for duel.py rows: validations (strip, q_live) and Δ/day vs BOOK by window, per k."""
import numpy as np
import pandas as pd

R = pd.read_parquet("/tmp/sf_dh_fresh/duel_rows.parquet")
OLD_END = "2027-04-04"
days = sorted(R.day.unique())
MID = days[len(days) // 2]

print(f"R3 {days[0]}..{days[-1]}: {len(days)} days, {len(R)} hours; halves split at {MID}")
print("\n== validation 1: our own book re-cleared on stripped curves must reproduce actual DA and our fill")
for lab, m in (("old <=04-04", R.day <= OLD_END), ("new >=04-05", R.day > OLD_END)):
    x = R[m]
    dcp = (x["OWN|cp"] - x.da).abs(); dq = (x["OWN|q"] - x.q_own).abs()
    print(f"  {lab}: n{len(x)} |cp-DA| median {dcp.median():.3f} p95 {dcp.quantile(.95):.3f} share<0.5 {(dcp < .5).mean():.3f} | "
          f"|q-q_own| median {dq.median():.3f} p95 {dq.quantile(.95):.3f} share<0.5 {(dq < .5).mean():.3f}")
print("\n== validation 2: harness q_live (jump 80/40) vs the live net fill on days the live book was exactly jump80-njump40 (no MM)")
m = R.strat.str.contains("jump80-njump40") & ~R.strat.str.contains("rhat")
x = R[m]
print(f"  days {x.day.nunique()}, corr {np.corrcoef(x.q80, x.q_own)[0, 1]:.4f}, MAE {np.abs(x.q80 - x.q_own).mean():.2f} MW, mean|q_own| {x.q_own.abs().mean():.1f}")


def daily(n, k):
    q, cp = R[n + "|q"], R[n + "|cp"]
    return (q * (R.rt - k * (q - R.q_own) - cp)).groupby(R.day).sum()


def st(x):
    x = x.dropna(); n = len(x)
    t = x.mean() / x.std(ddof=1) * np.sqrt(n)
    ex5 = x.sort_values().iloc[:-5].mean()
    return f"n{n:3d} {x.mean():+7,.0f} t{t:+5.2f} ex5{ex5:+7,.0f}"


W = [("R3 all", days[0], days[-1]), ("R3 old <=04-04", days[0], OLD_END), ("R3 new 04-05..07-03", "2027-04-05", "2027-07-03"),
     ("07-04..end", "2027-07-04", days[-1]),
     ("H1", days[0], days[len(days) // 2 - 1]), ("H2", MID, days[-1])]
for k in (0.0087, 0.02, 0.028):
    base = daily("BOOK", k)
    print(f"\n===== k={k}  (curve re-clear, own orders stripped; Δ/day vs BOOK; ex5 = mean Δ without its 5 best days)")
    print("  BOOK level: " + " | ".join(f"{w} {base[(base.index >= a) & (base.index <= b)].mean():+,.0f}" for w, a, b in W))
    for n in ("UNI", "BL", "BOOK120", "MMJ60", "UNI1.0", "OWN"):
        d = daily(n, k) - base
        print(f"  {n:6s} " + " | ".join(f"{w}: {st(d[(d.index >= a) & (d.index <= b)])}" for w, a, b in W))

print("\n== k=0.02 mean Δ/day vs BOOK by hour block, R3 all")
for n in ("UNI", "BL", "BOOK120"):
    out = {}
    for blk, hs in (("00-05", range(6)), ("06-11", range(6, 12)), ("12-17", range(12, 18)), ("18-23", range(18, 24))):
        x = R[R.h.isin(hs)]
        f = lambda c: (x[c + "|q"] * (x.rt - 0.02 * (x[c + "|q"] - x.q_own) - x[c + "|cp"])).groupby(x.day).sum()
        out[blk] = round((f(n) - f("BOOK")).reindex(days, fill_value=0).mean())
    print(" ", n, out)
print("\nmean |q| R3:", {n: round(R[n + "|q"].abs().mean(), 1) for n in ("BOOK", "UNI", "BL", "BOOK120", "MMJ60", "UNI1.0", "OWN")})
print("corr q UNI vs BOOK:", round(np.corrcoef(R["UNI|q"], R["BOOK|q"])[0, 1], 3))

print("\n== BL - BOOK120 at k=0.02: value of the MM half on top of the jump-120/60 book")
d = daily("BL", 0.02) - daily("BOOK120", 0.02)
print("  " + " | ".join(f"{w}: {st(d[(d.index >= a) & (d.index <= b)])}" for w, a, b in W))
