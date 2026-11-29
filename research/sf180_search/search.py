"""Walk-forward search for the 180 MW book (see README.md). Proxy as in research/scripts/live_impact/night_block.py.

Run: .venv/bin/python -I research/sf180_search/search.py > research/sf180_search/out.txt
"""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
K_SIZE, KC = 0.0195, 0.0205
KS = (0.0087, 0.0195, 0.028)
WORLDS = (1, 2, 3)


def load() -> pd.DataFrame:
    tab = pd.read_pickle(ROOT / "research" / "live_impact" / "out" / "crowd_table.pkl")
    g = tab[tab.d >= "2025-07-31"].dropna(subset=["S", "s_hat"]).copy()
    full = g.groupby("d").hr.transform("size") == 24
    return g[full].reset_index(drop=True)


def hrs(hr: pd.Series, a: int, b: int) -> pd.Series:
    return hr.between(a, b) if a <= b else (hr >= a) | (hr <= b)


def day_pnl(g, q, k, w):
    s = g.S + k * g.own - KC * (w - 1) * g.others
    return (q * (s - k * q)).groupby(g.d).sum()


def trailing_hour_pnl(g, base, k, w, n):
    """Per (day, hour): proxy PnL of the base book over the trailing n days ≤ D−2 (causal)."""
    s = g.S + k * g.own - KC * (w - 1) * g.others
    p = (base * (s - k * base)).values
    m = pd.DataFrame({"d": g.d, "hr": g.hr, "p": p}).pivot(index="d", columns="hr", values="p")
    tr = m.shift(2).rolling(n, min_periods=max(7, n // 2)).sum()
    return pd.Series(tr.stack().reindex(pd.MultiIndex.from_arrays([g.d, g.hr])).values, index=g.index)


def candidates(g, cap, w, train_days, k_sel=0.028):
    """name -> q Series. Rules that need fitting use only train_days (fixed) or trailing data (adaptive)."""
    sq = np.clip(g.s_hat / (2 * K_SIZE), -cap, cap)
    out = {"full": sq, "live": sq.where(~hrs(g.hr, 0, 5), 0)}
    for a in list(range(18, 24)) + [0, 1, 2]:
        for b in range(2, 9):
            if a <= b and b - a < 2:
                continue
            m = hrs(g.hr, a, b)
            for f in (0, 0.25, 0.5):
                out[f"win {a:02d}-{b:02d} f{f}"] = sq.where(~m, f * sq)
    tr = g.d.isin(train_days)
    # per-hour greedy on train (60 MW actual world, as selection)
    sq60 = np.clip(g.s_hat / (2 * K_SIZE), -60, 60)
    s60 = g.S + k_sel * g.own
    hp = (sq60 * (s60 - k_sel * sq60))[tr].groupby(g.hr[tr]).mean()
    bad = set(hp[hp < 0].index)
    out["greedy hours"] = sq.where(~g.hr.isin(bad), 0)
    out["greedy hours f0.5"] = sq.where(~g.hr.isin(bad), 0.5 * sq)
    # adaptive trailing per-hour drop (trailing PnL evaluated with the actual 60 MW book in the actual world)
    for n in (14, 28, 42):
        t = trailing_hour_pnl(g, sq60, k_sel, 1, n)
        drop = t < 0
        out[f"adapt{n}"] = sq.where(~drop, 0)
        out[f"adapt{n}+live"] = sq.where(~(drop | hrs(g.hr, 0, 5)), 0)
        out[f"adapt{n} f0.5"] = sq.where(~drop, 0.5 * sq)
    # crowd-aware cap: F̂ = a·Ŝ + b fitted on train, scaled by w
    a, b = np.polyfit(g.s_hat[tr], g.others[tr], 1)
    fh = (a * g.s_hat + b).abs() * w
    for qt in (0.5, 0.7, 0.85):
        thr = np.quantile((a * g.s_hat[tr] + b).abs(), qt) * 1.0  # threshold in 60 MW crowd units
        for c in (0, 0.5):
            out[f"crowdcap q{qt} c{c}"] = sq.where(fh <= thr, c * sq)
            out[f"crowdcap q{qt} c{c}+live"] = out[f"crowdcap q{qt} c{c}"].where(~hrs(g.hr, 0, 5), 0)
    for qm in (60, 90, 120):
        if qm < cap:
            out[f"qmax {qm}"] = sq.clip(-qm, qm)
            out[f"qmax {qm}+live"] = out[f"qmax {qm}"].where(~hrs(g.hr, 0, 5), 0)
    return out, (a, b)


def tstat(d):
    return d.mean() / (d.std(ddof=1) / np.sqrt(len(d)) + 1e-12)


def main():
    pd.set_option("display.width", 250)
    pd.set_option("display.max_rows", 400)
    g = load()
    days = sorted(g.d.unique())
    half = len(days) // 2
    A, B = days[:half], days[half:]
    print(f"{len(days)} full days {days[0]}..{days[-1]}; train A {A[0]}..{A[-1]} ({len(A)}), test B {B[0]}..{B[-1]} ({len(B)})")

    # 1) selection on A at 60 MW actual, K 0.028
    c60, ab = candidates(g, 60, 1, A)
    print(f"crowd fit on A: others = {ab[0]:.2f}·Ŝ + {ab[1]:.1f}")
    P = {k: {n: day_pnl(g, q, k, 1) for n, q in c60.items()} for k in KS}
    rows = []
    for n in c60:
        r = {"name": n}
        for k in KS:
            d = P[k][n] - P[k]["live"]
            df = P[k][n] - P[k]["full"]
            r[f"A_vs_live@{k}"] = d[A].mean()
            r[f"B_vs_live@{k}"] = d[B].mean()
            r[f"B_vs_full@{k}"] = df[B].mean()
        d = P[0.028][n] - P[0.028]["live"]
        r["t_all_vs_live"] = tstat(d)
        r["t_B_vs_live"] = tstat(d[B])
        r["ex_top5_all"] = d.drop(d.abs().nlargest(5).index).mean()
        r["mean_all"] = P[0.028][n].mean()
        rows.append(r)
    T = pd.DataFrame(rows).set_index("name")
    T["sel_rank"] = T["A_vs_live@0.028"].rank(ascending=False)
    print("\n== 60 MW, EUR/day, top 25 by TRAIN-half (A) Δ vs live (K 0.028 selection) ==")
    cols = ["A_vs_live@0.028", "B_vs_live@0.0087", "B_vs_live@0.0195", "B_vs_live@0.028", "B_vs_full@0.028",
            "t_B_vs_live", "t_all_vs_live", "ex_top5_all", "mean_all"]
    print(T.sort_values("A_vs_live@0.028", ascending=False)[cols].head(25).round(2).to_string())
    print("\n== reference rows ==")
    ref = [n for n in ["full", "live", "win 00-05 f0.5", "win 22-05 f0", "win 20-05 f0", "win 00-07 f0",
                       "win 23-06 f0", "greedy hours", "adapt28", "adapt28+live", "qmax 60"] if n in T.index]
    print(T.loc[ref, cols].round(2).to_string())

    # family winners (best on A within family)
    fam = {"window": [n for n in T.index if n.startswith("win")], "greedy": [n for n in T.index if n.startswith("greedy")],
           "adaptive": [n for n in T.index if n.startswith("adapt")], "crowdcap": [n for n in T.index if n.startswith("crowdcap")]}
    picks = {f: T.loc[ns, "A_vs_live@0.028"].idxmax() for f, ns in fam.items()}
    print("\nfamily picks on A:", picks)

    # 2) 180 MW projection on B and all days, crowd x1/x2/x3 for the picks + live + full
    print("\n== 180 MW projection, EUR/day: book mean and Δ vs live (t), test half B and all days ==")
    names = ["full", "live"] + sorted(set(picks.values())) + ["win 00-05 f0.5", "qmax 120+live", "qmax 90+live"]
    out = []
    for w in WORLDS:
        c180, _ = candidates(g, 180, w, A)
        for k in KS:
            base = day_pnl(g, c180["live"], k, w)
            for n in names:
                if n not in c180:
                    continue
                p = day_pnl(g, c180[n], k, w)
                d = p - base
                out.append({"world": f"x{w}", "K": k, "name": n, "book_B": p[B].mean(), "book_all": p.mean(),
                            "d_B": d[B].mean(), "t_B": tstat(d[B]) if n != "live" else np.nan,
                            "d_all": d.mean(), "t_all": tstat(d) if n != "live" else np.nan,
                            "ex5_all": d.drop(d.abs().nlargest(5).index).mean()})
    O = pd.DataFrame(out)
    print(O.round(2).to_string(index=False))

    # 3) months for top picks at 60 MW
    print("\n== 60 MW monthly Δ vs live, K 0.028 ==")
    mon = pd.DataFrame({n: (P[0.028][n] - P[0.028]["live"]).groupby(lambda d: d[:7]).mean()
                        for n in ["full"] + sorted(set(picks.values())) + ["win 00-05 f0.5"]})
    print(mon.round(0).to_string())

    # 4) by hour at 60 MW: B-half mean PnL of the full book per hour (where does it lose now?)
    sq = c60["full"]
    s = g.S + 0.028 * g.own
    ph = (sq * (s - 0.028 * sq))
    byh = pd.DataFrame({"A": ph[g.d.isin(A)].groupby(g.hr).sum() / len(A), "B": ph[g.d.isin(B)].groupby(g.hr).sum() / len(B),
                        "others_align_A": (g.others * np.sign(g.s_hat))[g.d.isin(A)].groupby(g.hr).mean(),
                        "others_align_B": (g.others * np.sign(g.s_hat))[g.d.isin(B)].groupby(g.hr).mean()})
    print("\n== full book per hour at 60 MW, EUR/day ==")
    print(byh.round(0).T.to_string())


if __name__ == "__main__":
    main()
