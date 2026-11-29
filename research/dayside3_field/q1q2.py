"""Q1: does the field's aggregate position explain R_res on the same day (by era)?  Q2: is it predictable at the gate?

  .venv/bin/python -I research/dayside3_field/q1q2.py  (reads data/dayside3_field/hourly.parquet, teams.parquet)
Day = hours 06–23 UTC. Eras: 20 MW (<2025-07-31), 60 MW (>=2025-07-31); 180 MW not in data yet (krejzac cap_mw ≤ 60).
Gate legality: crowd_{D-1} (curves of D-1 published when D-1 cleared, before the gate of D); krejzac team PnL needs
D's realised prices -> lag 2. Ŝ_D is our own gate signal.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
D3 = ROOT / "data/dayside3_field"
HOLD = pd.Timestamp("2026-08-26", tz="UTC")


def ols(y, X, names, hac=True):
    X = np.column_stack([np.ones(len(y))] + [np.asarray(x, float) for x in X])
    y = np.asarray(y, float)
    b, *_ = np.linalg.lstsq(X, y, rcond=None)
    e = y - X @ b
    XtXi = np.linalg.pinv(X.T @ X)
    if hac:
        L = int(np.floor(4 * (len(y) / 100) ** (2 / 9)))
        u = X * e[:, None]
        S = u.T @ u
        for l in range(1, L + 1):
            G = u[l:].T @ u[:-l]
            S += (1 - l / (L + 1)) * (G + G.T)
        V = XtXi @ S @ XtXi
    else:
        V = XtXi * (e @ e) / (len(y) - X.shape[1])
    t = b / np.sqrt(np.diag(V))
    r2 = 1 - (e @ e) / ((y - y.mean()) @ (y - y.mean()))
    return {n: (b[i + 1], t[i + 1]) for i, n in enumerate(names)}, r2


def fmt(res):
    co, r2 = res
    return " ".join(f"{n} {b:+.3f} (t {t:+.1f})" for n, (b, t) in co.items()) + f"  R² {r2:.2f}"


def load():
    H = pd.read_parquet(D3 / "hourly.parquet")
    H["era"] = np.where(H.cap == 20, "20", "60")
    H["day"] = H.index.floor("D")
    H["hr"] = H.index.hour
    return H


def daily(H):
    h = H[H.hr >= 6]
    d = h.groupby("day").agg(crowd=("crowd", "mean"), s=("s", "mean"), y=("spread", "mean"), rr=("k_residual", "mean"),
                             era=("era", "first"), ncrowd=("crowd", "count"), da=("da", "mean"))
    d["fund"] = d.y - d.rr
    return d


def main():
    H = load()
    d = daily(H)
    d = d.reindex(pd.date_range(d.index.min(), d.index.max(), freq="D", tz="UTC"))
    d["crowd_l1"] = d.crowd.shift(1)
    d["crowd_l2"] = d.crowd.shift(2)
    d["s_l1"] = d.s.shift(1)
    d["rr_l2"] = d.rr.shift(2)
    ok = d.dropna(subset=["crowd", "s", "rr"])
    print("== Q1 day level (06–23 mean): R_res and y on field crowd (MW) and Ŝ")
    for e in ["20", "60"]:
        g = ok[ok.era == e]
        for lab, gg in [("all", g), ("pre-hold", g[g.index < HOLD]), ("hold", g[g.index >= HOLD])]:
            if len(gg) < 15:
                continue
            print(f" era {e} {lab:8s} n {len(gg):3d}  corr(crowd,rr) {gg.crowd.corr(gg.rr):+.2f}  corr(crowd,s) {gg.crowd.corr(gg.s):+.2f}"
                  f"  sd crowd {gg.crowd.std():.0f} MW")
            print("   rr ~ s          :", fmt(ols(gg.rr, [gg.s], ["s"])))
            print("   rr ~ crowd      :", fmt(ols(gg.rr, [gg.crowd / 100], ["crowd/100"])))
            print("   rr ~ s + crowd  :", fmt(ols(gg.rr, [gg.s, gg.crowd / 100], ["s", "crowd/100"])))
            print("   y  ~ s + crowd  :", fmt(ols(gg.y, [gg.s, gg.crowd / 100], ["s", "crowd/100"])))
    # impact per MW of crowd vs per MW of cap: €/MWh per 100 MW
    print("\n== Q1 hourly within day (demeaned by day): rr_h ~ crowd_h")
    h = H[(H.hr >= 6)].dropna(subset=["crowd", "s", "k_residual"]).copy()
    for c in ["crowd", "s", "k_residual", "spread"]:
        h[c + "_w"] = h[c] - h.groupby("day")[c].transform("mean")
    for e in ["20", "60"]:
        g = h[h.era == e]
        print(f" era {e} n {len(g)}  rr_w ~ s_w + crowd_w:", fmt(ols(g.k_residual_w, [g.s_w, g.crowd_w / 100], ["s_w", "crowd_w/100"], hac=False)))

    print("\n== Q2 predictability of day crowd at gate")
    for e in ["20", "60"]:
        g = d[(d.era == e)].dropna(subset=["crowd", "s", "crowd_l1", "crowd_l2"])
        print(f" era {e} n {len(g)} corr(crowd, crowd_l1) {g.crowd.corr(g.crowd_l1):+.2f} corr(crowd, s) {g.crowd.corr(g.s):+.2f}")
        print("   crowd ~ s               :", fmt(ols(g.crowd, [g.s], ["s"])))
        print("   crowd ~ s + crowd_l1    :", fmt(ols(g.crowd, [g.s, g.crowd_l1], ["s", "crowd_l1"])))
        g = g.assign(cres=g.crowd - np.poly1d(np.polyfit(g.s, g.crowd, 1))(g.s))
        g["cres_l1"] = g.cres.shift(1)
        gg = g.dropna(subset=["cres_l1"])
        print(f"   crowd⊥s persistence corr(cres, cres_l1) {gg.cres.corr(gg.cres_l1):+.2f}")
        print("   rr ~ s + cres           :", fmt(ols(gg.rr, [gg.s, gg.cres / 100], ["s", "cres/100"])))
        print("   rr ~ s + cres_l1 (gate) :", fmt(ols(gg.rr, [gg.s, gg.cres_l1 / 100], ["s", "cres_l1/100"])))
    print("\n== Q1/Q2 decomposition: R_res = impact, fund = y − R_res = field's information; and gate-legal crowd_l1 on y")
    for e in ["20", "60"]:
        g = d[d.era == e].dropna(subset=["crowd", "s", "crowd_l1", "rr"])
        print(f" era {e} n {len(g)}")
        print("   fund ~ s + crowd    :", fmt(ols(g.fund, [g.s, g.crowd / 100], ["s", "crowd/100"])))
        print("   y    ~ s            :", fmt(ols(g.y, [g.s], ["s"])))
        print("   y    ~ s + crowd_l1 :", fmt(ols(g.y, [g.s, g.crowd_l1 / 100], ["s", "crowd_l1/100"])))

    # krejzac per-team PnL -> implied field position (Σ_others pnl / Σ_24h spread = MW if q constant); all 20 MW days
    T = pd.read_parquet(D3 / "teams.parquet")
    T["day"] = pd.to_datetime(T.day).dt.tz_localize("UTC")
    ssum = H.groupby("day").spread.sum()
    T["imp"] = T.pnl / T.day.map(ssum)
    imp = T[~T.is_us].groupby("day").imp.sum()
    imp = imp[ssum.reindex(imp.index).abs() >= 200]  # |Σ spread| small -> implied MW undefined
    d["imp"] = imp.reindex(d.index)
    d["imp_l2"] = d.imp.shift(2)  # krejzac day D settles after D's delivery -> known at gate D+2
    print("\n== krejzac implied field position (all days incl. 2025-01..05 without curves)")
    for e in ["20", "60"]:
        g = d[(d.era == e)].dropna(subset=["imp", "s", "rr"])
        gc = g.dropna(subset=["crowd"])
        print(f" era {e} n {len(g)}  corr(imp, decoded crowd) {gc.imp.corr(gc.crowd):+.2f} (n {len(gc)})  corr(imp,s) {g.imp.corr(g.s):+.2f}")
        print("   rr ~ s + imp        :", fmt(ols(g.rr, [g.s, g.imp / 100], ["s", "imp/100"])))
        print("   fund ~ s + imp      :", fmt(ols(g.fund, [g.s, g.imp / 100], ["s", "imp/100"])))
        g2 = g.dropna(subset=["imp_l2"])
        print("   y ~ s + imp_l2 (gate):", fmt(ols(g2.y, [g2.s, g2.imp_l2 / 100], ["s", "imp_l2/100"])))
    top = ["Els Quantre Fantàstics", "Gaians", "nahé op(i)ce", "fritezovane opice", "aLLMighty aLLMonds", "gex"]
    P = T.pivot_table(index="day", columns="team", values="imp")
    P = P[ssum.reindex(P.index).abs().to_numpy() >= 200][top].shift(2)  # NB shift on available rows ~ lag ≥ 2
    g = d.join(P)
    g = g[g.era == "60"].dropna(subset=top + ["s", "y"])
    print(f"\n== top-6 teams' lag-2 implied sides, 60 MW, n {len(g)}")
    print("   y ~ s + top6 :", fmt(ols(g.y, [g.s] + [g[c] / 100 for c in top], ["s"] + [c[:6] for c in top])))
    d.to_parquet(D3 / "daily.parquet")


if __name__ == "__main__":
    main()
