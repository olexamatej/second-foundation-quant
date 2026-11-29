"""Was the 07-01..09-10 drawdown (live = rhatu0.55, 1dc4ceb) caused by the UNI ladder or by the market?
Uses duel.py rows (curve re-clear, own orders stripped). ACTUAL = pnl_vm.jsonl pnl_eur."""
import json
import sys
import numpy as np
import pandas as pd

A, Z = "2027-07-01", "2027-09-10"
K = float(sys.argv[1]) if len(sys.argv) > 1 else 0.02
R = pd.read_parquet("/tmp/sf_dh_fresh/duel_rows.parquet")
R = R[(R.day >= A) & (R.day <= Z)].copy()
assert R.strat.str.endswith("rhatu0.55").all(), R.strat.unique()
act = {}
for l in open("/tmp/sf_r3x/fresh/pnl_vm.jsonl"):
    r = json.loads(l)
    if A <= r["day"] <= Z and not r.get("voided_by"):
        act[r["day"]] = r["pnl_eur"]
ACT = pd.Series(act).sort_index()

V = ["OWN", "UNI", "BOOK", "BL", "MM0"]
for n in V:
    R[n] = R[n + "|q"] * (R.rt - K * (R[n + "|q"] - R.q_own) - R[n + "|cp"])
D = R.groupby("day")[V].sum()
D["ACTUAL"] = ACT
D["MMpart"] = D.UNI - D.BOOK

print(f"window {A}..{Z}: {len(D)} days, live strategy all ...rhatu0.55; k={K} (OWN/ACTUAL have q = q_own, so k drops out)")
print("validation OWN re-clear vs ACTUAL daily: corr %.4f MAE %.0f" % (np.corrcoef(D.OWN, D.ACTUAL)[0, 1], (D.OWN - D.ACTUAL).abs().mean()))
print("UNI re-clear vs ACTUAL daily:          corr %.4f MAE %.0f  (mean |day ACTUAL| %.0f)" % (
    np.corrcoef(D.UNI, D.ACTUAL)[0, 1], (D.UNI - D.ACTUAL).abs().mean(), D.ACTUAL.abs().mean()))
print("UNI re-clear q vs live net fill, hourly: corr %.4f MAE %.1f MW" % (np.corrcoef(R["UNI|q"], R.q_own)[0, 1], (R["UNI|q"] - R.q_own).abs().mean()))


def dd(x):
    c = x.cumsum(); return (c - c.cummax()).min()


print("\n%-7s %10s %9s %10s %9s" % ("", "cum", "mean/d", "maxDD", "t(vs BOOK)"))
for n in ["ACTUAL", "UNI", "BOOK", "BL", "MM0"]:
    x = D[n]; d = x - D.BOOK
    t = d.mean() / d.std() * np.sqrt(len(d)) if n != "BOOK" else np.nan
    print("%-7s %+10.0f %+9.0f %+10.0f %9.2f" % (n, x.sum(), x.mean(), dd(x), t))
c = D.ACTUAL.cumsum(); pk = c.cummax(); end = (c - pk).idxmin(); start = c[:end].idxmax()
print(f"ACTUAL maxDD from {start} to {end}: {c[end] - c[start]:+,.0f}; same span UNI {D.UNI[start:end].sum() - D.UNI[start]:+,.0f} "
      f"BOOK {D.BOOK[start:end].sum() - D.BOOK[start]:+,.0f} BL {D.BL[start:end].sum() - D.BL[start]:+,.0f} MM0 {D.MM0[start:end].sum() - D.MM0[start]:+,.0f}")


def blocks(day_set, title):
    print(f"\n== {title}")
    x = R[R.day.isin(day_set)]
    print("%-11s %8s %8s %8s %8s %8s %8s | UNI-BOOK by block 00-05/06-11/12-17/18-23 | BOOK by block" % ("day", "ACTUAL", "UNI", "BOOK", "UNI-BOOK", "MM0", "BL"))
    for d in sorted(day_set):
        y = x[x.day == d]
        bk = lambda n: [round(float(y[(y.h >= a) & (y.h < a + 6)][n].sum()) / 1e3, 1) for a in (0, 6, 12, 18)]
        mb = [u - b for u, b in zip(bk("UNI"), bk("BOOK"))]
        print("%-11s %+8.0f %+8.0f %+8.0f %+8.0f %+8.0f %+8.0f | %s | %s" % (
            d, D.ACTUAL[d], D.UNI[d], D.BOOK[d], D.MMpart[d], D.MM0[d], D.BL[d], [round(float(v), 1) for v in mb], bk("BOOK")))
    s = D.loc[sorted(day_set)].sum()
    print("%-11s %+8.0f %+8.0f %+8.0f %+8.0f %+8.0f %+8.0f" % ("SUM", s.ACTUAL, s.UNI, s.BOOK, s.MMpart, s.MM0, s.BL))
    print("  sum by block (k EUR):", {n: [round(float(x[(x.h >= a) & (x.h < a + 6)][n].sum()) / 1e3, 1) for a in (0, 6, 12, 18)] for n in ["UNI", "BOOK", "MM0"]})
    # ladder vs selector: UNI centre is R_hat + .55 q; how far was R_hat from realised on those days
    print("  mean (rt - rhat) %.1f, mean (rt - da) %.1f, mean (da - rhat) %.1f EUR/MWh; mean q: UNI %.1f BOOK %.1f" % (
        (x.rt - x.rhat).mean(), (x.rt - x.da).mean(), (x.da - x.rhat).mean(), x["UNI|q"].mean(), x["BOOK|q"].mean()))


blocks(pd.date_range("2027-08-31", "2027-09-07").strftime("%Y-%m-%d").tolist(), "08-31..09-07")
blocks(D.ACTUAL.nsmallest(8).index.tolist(), "8 worst ACTUAL days in the window")
D.to_csv("/tmp/sf_dh_fresh/crash_daily.csv")
