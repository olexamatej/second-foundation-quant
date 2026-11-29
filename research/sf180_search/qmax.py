"""180 MW size cap Qmax (with the live 00-05 drop): walk-forward grid per crowd world. See README.md.

Run: .venv/bin/python -I research/sf180_search/qmax.py > research/sf180_search/out_qmax.txt
"""
import numpy as np
import pandas as pd

from search import K_SIZE, KS, WORLDS, day_pnl, hrs, load, tstat

GRID = (30, 45, 60, 75, 90, 120, 150, 180)


def book(g, qmax, night=True):
    q = np.clip(g.s_hat / (2 * K_SIZE), -qmax, qmax)
    return q.where(~hrs(g.hr, 0, 5), 0) if night else q


def main():
    pd.set_option("display.width", 250)
    g = load()
    days = sorted(g.d.unique())
    A, B = days[: len(days) // 2], days[len(days) // 2:]
    rows = []
    for w in WORLDS:
        for k in KS:
            base = day_pnl(g, book(g, 180), k, w)
            for qm in GRID:
                p = day_pnl(g, book(g, qm), k, w)
                d = p - base
                rows.append({"world": w, "K": k, "Qmax": qm, "A": p[A].mean(), "B": p[B].mean(), "all": p.mean(),
                             "dB": d[B].mean(), "tB": tstat(d[B]) if qm < 180 else np.nan,
                             "d_all": d.mean(), "t_all": tstat(d) if qm < 180 else np.nan,
                             "ex5": d.drop(d.abs().nlargest(5).index).mean() if qm < 180 else 0.0,
                             "months+": int(((d.groupby(lambda x: x[:7]).mean()) > 0).sum()),
                             "months-": int(((d.groupby(lambda x: x[:7]).mean()) < 0).sum())})
    R = pd.DataFrame(rows)
    print("180 MW book with the 00-05 drop, cap Qmax; Δ vs Qmax 180 (= live at 180). EUR/day.")
    print(R.round(2).to_string(index=False))
    print("\n== walk-forward: Qmax picked on A (max A mean) per world×K, reported on B ==")
    for (w, k), r in R.groupby(["world", "K"]):
        pick = r.loc[r.A.idxmax()]
        print(f"x{w} K {k}: pick Qmax {int(pick.Qmax)} on A; B Δ vs 180 {pick.dB:,.0f} (t {pick.tB:.2f})")
    print("\n== robust pick: Qmax maximising the worst world (A, K 0.0195) ==")
    a = R[R.K == 0.0195].pivot(index="Qmax", columns="world", values="A")
    print(a.round(0).to_string())
    print("minimax on A:", int(a.min(axis=1).idxmax()))
    b = R[R.K == 0.0195].pivot(index="Qmax", columns="world", values="B")
    print("B means by world (K 0.0195):\n", b.round(0).to_string())
    # same rule on the actual 60 MW data: does a cap below 60 help there? (x1 only, sanity)
    print("\n== actual 60 MW: Qmax ≤ 60 with the 00-05 drop, Δ vs 60, K 0.028 ==")
    base = day_pnl(g, book(g, 60), 0.028, 1)
    for qm in (30, 45, 60):
        d = day_pnl(g, book(g, qm), 0.028, 1) - base
        print(qm, f"A {d[A].mean():,.0f}  B {d[B].mean():,.0f}  t_all {tstat(d) if qm < 60 else 0:.2f}")
    # how often the cap binds at 180 MW
    q = (g.s_hat / (2 * K_SIZE)).abs()
    print("\nshare of hours with |Ŝ|/2K above: ", {qm: round(float((q > qm).mean()), 2) for qm in GRID})


if __name__ == "__main__":
    main()
