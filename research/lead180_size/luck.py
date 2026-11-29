"""Is the r3 leaderboard size-driven variance or edge? Plus hourly edge by |S_hat| bucket per era.

(1) cross-section at 180: corr(eff_mw, total), corr(eff_mw, |total|), corr(t-stat, total); r2->r3 and r3 H1->H2 persistence.
(2) team alpha beyond our signal and full_buy: intercept of pnl ~ sbook + fb, per round.
(3) sign(S)*y_ex by |S_hat| bucket (hours 06-23), per era and r3 month; slope of y_ex on S within bucket.
Run after leaders.py and sizing.py.
"""
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "/home/dev/projects/personal/second-foundation-quant/research/lead180_size")
from sizing import K0, hist_hours, live_hours  # noqa: E402

OUT = "/home/dev/projects/personal/second-foundation-quant/data/lead180_size"


def alpha(T, D, cap):
    t = T[T.cap == cap]
    dd = D[D.cap == cap].set_index("day")
    rows = []
    for n, g in t.groupby("team"):
        g = g.set_index("day")
        x = dd.loc[g.index]
        X = np.column_stack([np.ones(len(g)), x.sbook.values, x.fb.values])
        b, *_ = np.linalg.lstsq(X, g.pnl.values, rcond=None)
        e = g.pnl.values - X @ b
        se = np.sqrt(np.linalg.inv(X.T @ X)[0, 0] * (e @ e) / (len(e) - 3))
        rows.append(dict(team=n, alpha=b[0], alpha_t=b[0] / se, b_sbook=b[1], b_fb=b[2], mean=g.pnl.mean()))
    return pd.DataFrame(rows).set_index("team")


def main():
    T = pd.read_parquet(f"{OUT}/teams.parquet"); D = pd.read_parquet(f"{OUT}/days.parquet")
    p3 = pd.read_csv(f"{OUT}/profile_r3.csv", index_col=0).set_index("team")
    p2 = pd.read_csv(f"{OUT}/profile_r2.csv", index_col=0).set_index("team")
    print("=== (1) r3 cross-section (21 teams) ===")
    print(f"corr(eff_mw, total) {p3.eff_mw.corr(p3.total_k):+.2f}   corr(eff_mw, |total|) {p3.eff_mw.corr(p3.total_k.abs()):+.2f}"
          f"   spearman(eff_mw,total) {p3.eff_mw.corr(p3.total_k, method='spearman'):+.2f}")
    print(f"mean |t| of team means {p3.t.abs().mean():.2f} (pure-noise expectation ~0.80); teams with t>2: {(p3.t > 2).sum()}")
    print(f"r2 eff_mw (cap 60) median {p2.eff_mw.median():.1f} = {p2.eff_mw.median() / 60:.2f} cap; r3 median {p3.eff_mw.median():.1f} = {p3.eff_mw.median() / 180:.2f} cap")
    j = p2[["mean", "eff_mw"]].join(p3[["mean", "eff_mw"]], lsuffix="_r2", rsuffix="_r3")
    print(f"persistence r2->r3 mean pnl: spearman {j.mean_r2.corr(j.mean_r3, method='spearman'):+.2f};  eff_mw r2->r3 spearman {j.eff_mw_r2.corr(j.eff_mw_r3, method='spearman'):+.2f}")
    print(f"size scale-up r3/r2 eff_mw: median {(j.eff_mw_r3 / j.eff_mw_r2).median():.2f}x")
    t3 = T[T.cap == 180.0]
    days = sorted(t3.day.unique()); mid = days[len(days) // 2]
    h1 = t3[t3.day < mid].groupby("team").pnl.mean(); h2 = t3[t3.day >= mid].groupby("team").pnl.mean()
    print(f"r3 H1->H2 persistence spearman {h1.corr(h2, method='spearman'):+.2f} (split {mid})")
    t2 = T[T.cap == 60.0]; d2 = sorted(t2.day.unique()); m2 = d2[len(d2) // 2]
    a1 = t2[t2.day < m2].groupby("team").pnl.mean(); a2 = t2[t2.day >= m2].groupby("team").pnl.mean()
    print(f"r2 H1->H2 persistence spearman {a1.corr(a2, method='spearman'):+.2f}")
    print(j.assign(scale=j.eff_mw_r3 / j.eff_mw_r2).sort_values("mean_r3", ascending=False).round(2).to_string())

    print("\n=== (2) alpha beyond sign(S)*cap book and full_buy (EUR/d) ===")
    a3 = alpha(T, D, 180.0); a2_ = alpha(T, D, 60.0)
    A = a3.join(a2_, lsuffix="_r3", rsuffix="_r2").sort_values("mean_r3", ascending=False)
    print(A[["mean_r3", "alpha_r3", "alpha_t_r3", "b_sbook_r3", "mean_r2", "alpha_r2", "alpha_t_r2", "b_sbook_r2"]].round(2).to_string())

    print("\n=== (3) sign(S)*y_ex by |S_hat| bucket, hours 06-23 (EUR/MWh, day-clustered t) ===")
    L = live_hours(); Hh = hist_hours()
    sets = [("hist", Hh), ("r1_20", L[(L.era == "r1_20") & L.has_log]), ("r2_60", L[(L.era == "r2_60") & L.has_log]),
            ("r3_180", L[(L.era == "r3_180") & L.has_log])]
    bins = [0, 5, 10, 15, 25, 40, 1e9]
    rows = []
    for e, H in sets:
        H = H[H.hour >= 6].copy()
        H["e"] = np.sign(H.s) * (H.y + K0 * H.q_us)
        H["b"] = pd.cut(H.s.abs(), bins, right=False)
        for b, g in H.groupby("b", observed=True):
            dmean = g.groupby("day").e.mean()
            rows.append(dict(era=e, bucket=str(b), n=len(g), share=len(g) / len(H), edge=g.e.mean(),
                             t=dmean.mean() / dmean.std() * np.sqrt(len(dmean)) if len(dmean) > 2 else np.nan))
    B = pd.DataFrame(rows)
    print(B.pivot(index="bucket", columns="era", values="edge").round(2).to_string())
    print("t:\n", B.pivot(index="bucket", columns="era", values="t").round(2).to_string())
    print("share of hours:\n", B.pivot(index="bucket", columns="era", values="share").round(2).to_string())
    r3 = sets[3][1]; r3 = r3[r3.hour >= 6].copy()
    r3["e"] = np.sign(r3.s) * (r3.y + K0 * r3.q_us); r3["b"] = pd.cut(r3.s.abs(), [0, 15, 25, 1e9], right=False)
    print("\nr3 edge by month x bucket:\n", r3.pivot_table(index=r3.day.str[:7], columns="b", values="e", aggfunc="mean", observed=True).round(2).to_string())


if __name__ == "__main__":
    sys.exit(main())
