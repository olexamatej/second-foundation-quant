"""Diagnostics for the 80/40 jump overlay: day vs night legs, tail days, and |z| caps (risk fix candidates).
  .venv/bin/python -I research/opp180_jump/diag.py > research/opp180_jump/out_diag.txt
"""
import sys
from pathlib import Path
import numpy as np, pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eval import PERIODS, BQ, CAP, load, day_pnl, stat, fmt  # noqa: E402


def book(m, c, n, zcap=None, ncap=None):
    h = m.h.to_numpy()
    z = m.z.to_numpy()
    zd = np.clip(z, -zcap, zcap) if zcap else z
    zn = np.clip(z, -ncap, ncap) if ncap else z
    w = np.where(h < 12, 1.0, np.where(h < 18, 0.5, 0.0))
    q = BQ * m.S.to_numpy() + 2.0 * m["shape"].to_numpy() + c * zd * w
    q = np.where(h < 6, n * zn, q)
    return np.clip(q, -CAP, CAP)


def main():
    m = load()
    dz = m.groupby("day").z.first()
    print("share of days |z|>1 / >2 / >3 by period:")
    for p, a, b in PERIODS:
        s = dz[(dz.index >= a) & (dz.index < b)].abs()
        print(f"  {p:10s} {np.mean(s > 1):.2f} {np.mean(s > 2):.3f} {np.mean(s > 3):.3f}  max {s.max():.1f}")
    for k in (0.0195, 0.03):
        base0 = day_pnl(m, book(m, 0, 0), k)
        arms = {"80/40 live": (80, 40, None, None), "day leg 80/0": (80, 0, None, None), "night leg 0/40": (0, 40, None, None),
                "80/40 |z|<=2": (80, 40, 2, 2), "80/40 |z|<=1.5": (80, 40, 1.5, 1.5), "120/60 |z|<=1.5": (120, 60, 1.5, 1.5),
                "40/40": (40, 40, None, None), "60/60": (60, 60, None, None), "60/60 |z|<=2": (60, 60, 2, 2)}
        P = {a: day_pnl(m, book(m, *v), k) for a, v in arms.items()}
        print(f"\n===== K = {k}: overlay vs no-jump (EUR/day); 'vs live' = arm minus 80/40")
        for p, a, b in PERIODS:
            sel = (base0.index >= a) & (base0.index < b)
            print(f"-- {p} (n {sel.sum()})")
            for nm, v in P.items():
                d = (v - base0)[sel]; s = stat(d); vl = (v - P["80/40 live"])[sel]
                top5 = d.nlargest(5).sum() / d.sum() if d.sum() > 0 else np.nan
                print(f"  {nm:16s} {fmt(s)} top5 share {top5:5.2f} | vs live {vl.mean():+6.0f} t{vl.mean() / vl.std() * np.sqrt(len(vl)):+5.2f}")
    k = 0.0195
    d = (day_pnl(m, book(m, 80, 40), k) - day_pnl(m, book(m, 0, 0), k))
    print("\nworst/best 8 overlay days at 80/40, K 0.0195 (EUR, z):")
    for nm, s in (("worst", d.nsmallest(8)), ("best", d.nlargest(8))):
        print(f"  {nm}: " + ", ".join(f"{i} {v / 1e3:+.0f}k z{dz[i]:+.1f}" for i, v in s.items()))


def steps():
    """Paired candidate steps vs live 80/40 with ex-top-5 and Tier B z (HIST vs R3), both K."""
    m = load()
    cands = {"night 40->60 (80/60)": (80, 60), "night 40->80 (80/80)": (80, 80), "day 80->60 (60/40)": (60, 40),
             "day 80->120 (120/40)": (120, 40), "120/60": (120, 60), "60/60": (60, 60)}
    for k in (0.0195, 0.03):
        live = day_pnl(m, book(m, 80, 40), k)
        print(f"\n===== steps vs live 80/40, K = {k} (arm minus live, EUR/day)")
        for nm, (c, n) in cands.items():
            d = day_pnl(m, book(m, c, n), k) - live
            row, ts = f"  {nm:22s}", {}
            for p, a, b in PERIODS:
                s = stat(d[(d.index >= a) & (d.index < b)]); ts[p] = s["t"]
                row += f" {p} {s['mean']:+5.0f}(t{s['t']:+4.1f},ex5 {s['ex5']:+5.0f},w {s['worst'] / 1e3:+4.0f}k)"
            print(row + f"  zB {(ts['HIST'] + ts['R3']) / np.sqrt(2):+.2f}")


if __name__ == "__main__":
    main()
    steps()
