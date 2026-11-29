"""Increments (variant − NEW = live 2a9c2b4 book) from data/rev_solar/eval.parquet -> out_eval.txt
  nice .venv/bin/python -I research/rev_solar/analyze.py > research/rev_solar/out_eval.txt"""
import numpy as np, pandas as pd
from pathlib import Path
ROOT = Path("/home/dev/projects/personal/second-foundation-quant")
R = pd.read_parquet(ROOT / "data/rev_solar/eval.parquet")
NAMES = ["n5", "n10", "n20", "nb5", "nb10", "nb20", "nF1da", "nF2l17", "m5", "m10", "m20", "b5", "b10", "b20", "F1da", "F2l17"]
R3 = "2026-11-23"


def pnl(n, k):
    q, cp = R[n + "|q"], R[n + "|cp"]
    return (q * (R.rt - k * (q - R.q_own) - cp)).groupby(R.day).sum(min_count=1)


def tst(x):
    x = x.dropna()
    return (x.mean() / x.std() * np.sqrt(len(x))) if len(x) > 2 and x.std() > 0 else np.nan


def st(x):
    x = x.dropna()
    if len(x) < 3:
        return "n/a"
    ex5 = x.sort_values().iloc[:-5].mean()
    return f"n{len(x):3d} {x.mean():+6.0f} t{tst(x):+5.2f} ex5{ex5:+6.0f} worst{x.min():+7.0f}"


def win(d, a, b):
    return d[(d.index >= a) & (d.index < b)]


def delta(n, k, tag=""):
    """real caps; tag '@180' replaces pre-R3 days with the 180 MW counterfactual"""
    base = pnl(n, k) - pnl("NEW", k)
    if tag:
        alt = pnl(n + tag, k) - pnl("NEW" + tag, k)
        base = pd.concat([alt[alt.index < R3], base[base.index >= R3]])
    return base


# validation vs the audit's own NEW (same hours)
A = pd.read_parquet("/tmp/audit2a9/h2h.parquet")
m = R.merge(A[["t", "NEW|q", "NEW|cp"]], on="t", suffixes=("", "_a"))
print(f"validation: NEW vs audit NEW on {len(m)} common hours: max|dq| {np.abs(m['NEW|q'] - m['NEW|q_a']).max():.3g}, "
      f"max|dcp| {np.nanmax(np.abs(m['NEW|cp'] - m['NEW|cp_a'])):.3g}")
print(f"days {R.day.nunique()} {R.day.min()}..{R.day.max()}; R3 days {R[R.day >= R3].day.nunique()}; "
      f"FRESH (>=2027-08-08): n/a, no solar vintages on disk after 2027-07-01")
lv = pnl("NEW", 0.02)
print(f"NEW level/day k0.02: R2 {lv[lv.index < R3].mean():+.0f}, R3 {lv[lv.index >= R3].mean():+.0f}")

W = [("R2a 60", "2025-07-31", "2026-04-01", ""), ("R2b 60", "2026-04-01", R3, ""),
     ("R2a @180", "2025-07-31", "2026-04-01", "@180"), ("R2b @180", "2026-04-01", R3, "@180"),
     ("R3 H1", R3, "2027-04-01", ""), ("R3 H2", "2027-04-01", "9999", ""), ("R3", R3, "9999", ""),
     ("HIST real", "0", "9999", "")]
summ = {}
for k in (0.02, 0.0087, 0.028):
    print(f"\n=== k {k}: variant − NEW (EUR/day)")
    for n in NAMES:
        out = []
        for lab, a, b, tag in W:
            d = win(delta(n, k, tag), a, b)
            out.append(f"{lab}: {st(d)}")
            if k == 0.02:
                summ.setdefault(n, {})[lab] = d
        print(f"{n:7s} | " + " | ".join(out))

print("\n=== R3 monthly (180 MW, k 0.02), variant − NEW")
M = pd.DataFrame({n: delta(n, 0.02) for n in NAMES})
M = M[M.index >= R3]
print(M.groupby(M.index.str[:7]).mean().round(0).T.to_string())

print("\n=== verdict (k 0.02, real caps). FRESH n/a -> Tier A/B unreachable; PROMISING = t_hist>=2, ex5>0, R3 mean>0, no R3 half t<-1")
for n in NAMES:
    h = summ[n]["HIST real"]; ex5 = h.sort_values().iloc[:-5].mean()
    th, t1, t2, r3 = tst(h), tst(summ[n]["R3 H1"]), tst(summ[n]["R3 H2"]), summ[n]["R3"].mean()
    v = "PROMISING" if (th >= 2 and ex5 > 0 and r3 > 0 and min(t1, t2) >= -1) else "KILL"
    print(f"{n:7s} hist {h.mean():+6.0f} t{th:+5.2f} ex5 {ex5:+6.0f} worst {h.min():+7.0f} | R3 {r3:+6.0f} H1 t{t1:+5.2f} H2 t{t2:+5.2f} -> {v}")

print("\nmean |q| NEW", round(R["NEW|q"].abs().mean(), 1), {n: round(R[n + "|q"].abs().mean(), 1) for n in ["n5", "n10", "n20", "nb10"]})
print("corr z_solar vs jz(00h) / jlz over scored days:")
Z = pd.read_parquet(ROOT / "data/rev_solar/zday.parquet"); Z.index = pd.to_datetime(Z.index).strftime("%Y-%m-%d")
j = R[R.h == 0].set_index("day")[["jz", "jlz"]].join(Z)
for w_, a, b in (("R2", "0", R3), ("R3", R3, "9999"), ("all", "0", "9999")):
    s_ = j[(j.index >= a) & (j.index < b)]
    print(f"  {w_} n{len(s_)}: " + "  ".join(f"{c}: jz {s_[c].corr(s_.jz):+.3f} jlz {s_[c].corr(s_.jlz):+.3f}" for c in ("mean", "best")))
