"""Why did the fade fail on F? Per block: crowd size, corr with Ŝ, and the spread loading on net and net_hat.
Also K by month: day-level spread ~ Ŝ + net (realised) and spread ~ Ŝ + net_hat (gate model fit on A∪B).
Run: .venv/bin/python -I diag.py"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import frame as fr  # noqa: E402

s = fr.load().dropna(subset=["net"])
AB = s[s.index < fr.F0]
b = fr.fit(AB, "S+lag")
s["nh"] = fr.X(s, "S+lag") @ b
s["blk"] = np.where(s.index < fr.B0, "A", np.where(s.index < fr.F0, "B", "F"))
s["mon"] = s.index.strftime("%Y-%m")


def ols(y, cols):
    Xm = np.column_stack([np.ones(len(y))] + cols)
    beta, *_ = np.linalg.lstsq(Xm, y, rcond=None)
    e = y - Xm @ beta
    cov = np.linalg.inv(Xm.T @ Xm) * (e @ e) / (len(y) - Xm.shape[1])
    return beta, beta / np.sqrt(np.diag(cov))


print("block | sd net | mean net | corr(net,Ŝ) | MW per € Ŝ | hour: spread~Ŝ+net  b_S, K(t) | spread~Ŝ+nh  b_S, K(t) | day-level K net (t)")
for k, g in s.groupby("blk"):
    c = np.corrcoef(g.net, g.s_final)[0, 1]
    sl = np.polyfit(g.s_final, g.net, 1)[0]
    b1, t1 = ols(g.spread.to_numpy(), [g.s_final.to_numpy(), g.net.to_numpy()])
    b2, t2 = ols(g.spread.to_numpy(), [g.s_final.to_numpy(), g.nh.to_numpy()])
    d = g.groupby(g.index.floor("D"))[["spread", "s_final", "net", "nh"]].mean()
    b3, t3 = ols(d.spread.to_numpy(), [d.s_final.to_numpy(), d.net.to_numpy()])
    print(f"{k} | {g.net.std():5.0f} | {g.net.mean():+5.0f} | {c:.2f} | {sl:5.1f} | {b1[1]:.3f}, {b1[2]:+.4f} ({t1[2]:+.1f}) |"
          f" {b2[1]:.3f}, {b2[2]:+.4f} ({t2[2]:+.1f}) | {b3[2]:+.4f} ({t3[2]:+.1f})")
print("\nmonth | mean net | mean nh | mean spread | mean Ŝ | hour K on nh (t) given Ŝ | corr(Ŝ,spread)")
for m, g in s.groupby("mon"):
    b2, t2 = ols(g.spread.to_numpy(), [g.s_final.to_numpy(), g.nh.to_numpy()])
    print(f"{m} | {g.net.mean():+5.0f} | {g.nh.mean():+5.0f} | {g.spread.mean():+6.1f} | {g.s_final.mean():+6.1f} |"
          f" {b2[2]:+.4f} ({t2[2]:+.1f}) | {np.corrcoef(g.s_final, g.spread)[0,1]:+.2f}")
