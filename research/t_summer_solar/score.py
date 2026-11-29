"""Score reclear.parquet: Δ vs OWN re-clear per window, k 0.02 / 0.028; day-permutation placebo."""
from pathlib import Path
import numpy as np, pandas as pd

R = pd.read_parquet(Path(__file__).parent / "reclear.parquet")
NAMES = ["S8", "S16", "P", "SP"]


def daily(n, k):
    q, cp = R[n + "|q"], R[n + "|cp"]
    return (q * (R.rt - k * (q - R.q_own) - cp)).groupby(R.day).sum()


def st(x):
    x = x.dropna(); t = x.mean() / x.std() * np.sqrt(len(x)); mo = x.groupby(x.index.str[:7]).mean()
    return dict(n=len(x), mean=x.mean(), t=t, ex5=x.sort_values().iloc[:-5].mean(), worst=x.min(), wday=x.idxmin(),
                mo=f"{(mo > 0).sum()}/{len(mo)}", mos=" ".join(f"{v/1e3:+.1f}" for v in mo.values))


W = [("summer 2026 (60MW)", "2026-05-06", "2026-10-01"), ("summer 2027 (180MW)", "2027-04-01", "2027-10-01"),
     ("  2027 Apr-Jul", "2027-04-01", "2027-08-01"), ("  newest60 08-02..09-30", "2027-08-02", "2027-10-01"),
     ("winter 26/27 R3 (info)", "2026-11-23", "2027-04-01"), ("Oct-Dec 2027 (info)", "2027-10-01", "2027-12-20")]
for k in (0.02, 0.028):
    print(f"\n===== k={k}: Δ vs OWN re-clear (EUR/day). summer legs are season-gated; info rows = leg forced on outside season")
    base = daily("OWN", k)
    for n in NAMES:
        x = daily(n, k) - base
        for lab, a, b in W:
            s = st(x[(x.index >= a) & (x.index < b)])
            print(f"{n:4s} {lab:24s} n{s['n']:4d} {s['mean']:+8,.0f} t{s['t']:+5.2f} ex5{s['ex5']:+7,.0f} worst{s['worst']/1e3:+6.1f}k {s['wday']} mo+{s['mo']} [{s['mos']}]")
