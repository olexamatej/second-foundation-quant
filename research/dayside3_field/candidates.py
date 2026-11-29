"""Gate-time crowd predictor Ĉ and the pre-registered fix candidates, re-cleared on live 60 MW curves with the current
bot book (β=0.10 conviction ladder, book cap 180 and 60, WEAK_S 13, logged anchor d incl. HB14 where it was live).

  .venv/bin/python -I research/dayside3_field/candidates.py

Ĉ_{D,h}: walk-forward OLS refit at every gate on target days ≤ D−1 of the same cap era:
  crowd_{D,h} ~ hour dummies + Ŝ_{D,h} + crowd_{D−1,h} + mean_h crowd_{D−1}
Gate legality: crowd_{D−1} comes from the curves of D−1, released when D−1 cleared (gate D−2 12:00), so it is known at
gate D−1 12:00; the newest target row used for the fit is day D−1 (its own features are D−2), also released before
the gate. Ŝ_{D,h} is the gate signal. Nothing realised on D is used.
Ĉ⊥ = Ĉ − (walk-forward linear fit of Ĉ on Ŝ, same window): the part of the predicted crowd that is not a multiple of Ŝ.

PRE-REGISTERED (frozen before any PnL was computed; κ20 = 0.036 €/MWh per MW = day-level R_res ~ crowd slope on the
20 MW era, q1q2.py: −3.64 per 100 MW):
  A  full      Ŝ' = Ŝ − κ20·Ĉ
  B  perp      Ŝ' = Ŝ − κ20·Ĉ⊥
  C  level     Ŝ' = Ŝ − κ20·mean_day(Ĉ)                       (moves the day level, keeps the hourly shape)
  D  wf-κ      Ŝ' = Ŝ − κ_wf·Ĉ⊥, κ_wf = −coef of y on Ĉ⊥ given Ŝ (hourly, all prior days, both eras), clip [0, 0.05]
  E  uncrowded q·1.4 where sign(Ĉ⊥) ≠ sign(Ŝ) (field leans against us), q·0.7 where it leans with us; prices unchanged
Fix variants searched after the first pass (labelled as such): κ/2, perp with lag-only Ĉ, E with hour-shape only.
Evaluation: paired daily Δ vs baseline, PnL = n·(real − K·(n − n_act) − p_clear), K = 0.0195.
Windows: hist = 60 MW 2025-07-31..2026-08-25 (excluding the 30-day Ĉ burn-in), fresh holdout 2026-08-26..latest.
"""
from __future__ import annotations

import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from bot import strategy_v2 as v2  # noqa: E402
from bot import strategy_v2rs as rs  # noqa: E402
from bot._v2_backtest import clear_book  # noqa: E402

D3 = ROOT / "data/dayside3_field"
HOLD = pd.Timestamp("2026-08-26", tz="UTC")
K20 = 0.036
BETA = 0.10
LO, HI = -500.0, 4000.0
KS = 0.0195
BURN = 30


def hac_t(x):
    x = np.asarray(x, float)
    n = len(x)
    if n < 3:
        return np.nan
    L = int(np.floor(4 * (n / 100.0) ** (2.0 / 9.0)))
    e = x - x.mean()
    v = e @ e / n + 2 * sum((1 - l / (L + 1)) * (e[l:] @ e[:-l]) / n for l in range(1, L + 1))
    return float(x.mean() / np.sqrt(v / n)) if v > 0 else np.nan


def crowd_hat(H: pd.DataFrame) -> pd.DataFrame:
    """Walk-forward Ĉ, Ĉ⊥ and lag-only Ĉ per hour; refit at each gate on days ≤ D−1 of the same era."""
    H = H.copy()
    H["day"] = H.index.floor("D")
    H["hr"] = H.index.hour
    full = pd.date_range(H.index.min().floor("D"), H.index.max(), freq="h", tz="UTC")
    c = H.crowd.reindex(full)
    H["c_l1h"] = c.shift(24).reindex(H.index).to_numpy()
    dm = H.groupby("day").crowd.mean()
    dm = dm.reindex(pd.date_range(dm.index.min(), dm.index.max(), freq="D", tz="UTC"))
    H["c_dm1"] = H.day.map(dm.shift(1)).to_numpy()
    H["era"] = np.where(H.cap == 20, 20, 60)
    ok = H.dropna(subset=["crowd", "s", "c_l1h", "c_dm1"])
    days = sorted(ok.day.unique())
    out = []
    for D in days:
        era = ok.loc[ok.day == D, "era"].iloc[0]
        tr = ok[(ok.day < D) & (ok.era == era)]
        if tr.day.nunique() < BURN:
            continue
        te = ok[ok.day == D]

        def X(f, lag_only=False):
            cols = [np.eye(24)[f.hr.to_numpy()]] + ([] if lag_only else [f.s.to_numpy()[:, None]]) + \
                   [f.c_l1h.to_numpy()[:, None], f.c_dm1.to_numpy()[:, None]]
            return np.hstack(cols)
        b, *_ = np.linalg.lstsq(X(tr), tr.crowd.to_numpy(), rcond=None)
        bl, *_ = np.linalg.lstsq(X(tr, True), tr.crowd.to_numpy(), rcond=None)
        ch_tr = X(tr) @ b
        g = np.polyfit(tr.s.to_numpy(), ch_tr, 1)
        ch = X(te) @ b
        r = pd.DataFrame(index=te.index)
        r["chat"] = ch
        r["cperp"] = ch - np.polyval(g, te.s.to_numpy())
        r["clag"] = X(te, True) @ bl
        r["clag_perp"] = r.clag - np.polyval(np.polyfit(tr.s.to_numpy(), X(tr, True) @ bl, 1), te.s.to_numpy())
        # walk-forward κ: y on Ŝ and Ĉ⊥ over all prior days (both eras), in-sample Ĉ⊥ of the training window
        r["tr_n"] = tr.day.nunique()
        out.append(r)
    C = pd.concat(out)
    H = H.join(C, how="left")
    # κ_wf: expanding regression of spread on s and cperp using prior days only (rows where cperp exists)
    kw = {}
    z = H.dropna(subset=["cperp", "spread", "s"])
    z = z[z.hr >= 6]
    for D in sorted(z.day.unique()):
        tr = z[z.day < D]
        if tr.day.nunique() < BURN:
            kw[D] = np.nan
            continue
        Xm = np.column_stack([np.ones(len(tr)), tr.s, tr.cperp])
        b, *_ = np.linalg.lstsq(Xm, tr.spread.to_numpy(), rcond=None)
        kw[D] = float(np.clip(-b[2], 0.0, 0.05))
    H["kwf"] = H.day.map(kw)
    return H


def book(s, d, cap, m=1.0):
    """Current bot book (bot/strategy.beta_ladder) with an optional q multiplier m."""
    if not (np.isfinite(s) and np.isfinite(d)) or s == 0 or cap <= 0:
        return []
    q = min(cap, BETA * m * abs(s) / (2 * v2.K_REAL))
    n = 10
    na = min(n, max(1, round(n * rs.FRAC)))
    off = rs.WEAK_OFF if abs(s) < rs.WEAK_S else rs.OFF
    out = rs._tranches(s, d, q * rs.FRAC, na, LO, HI, off)
    out += rs._tranches(s, d, q * (1 - rs.FRAC), n - na, LO, HI, 0.0)
    return out


def reclear(recs, svec, cap, mvec=None):
    pnl = np.zeros(len(recs))
    rs.WEAK_S = 13.0
    for j, r in enumerate(recs):
        bk = book(float(svec[j]), float(r["d"]), cap, 1.0 if mvec is None else float(mvec[j]))
        if not bk:
            continue
        _, pb, fb = clear_book(r["p"], r["S"], r["D"], bk)
        n = float(sum(f if o[0] == "buy" else -f for o, f in zip(bk, fb)))
        pnl[j] = n * (r["real"] - KS * (n - r["net_act"]) - pb)
    return pnl


def stats(d: pd.Series):
    d = d.dropna()
    ex5 = d.drop(d.nlargest(5).index).sum()
    h = len(d) // 2
    t1, t2 = hac_t(d.iloc[:h]), hac_t(d.iloc[h:])
    ms = d.groupby(d.index.strftime("%y%m")).mean()
    return dict(n=len(d), mean=d.mean(), t=hac_t(d), ex5=ex5, t_h1=t1, t_h2=t2,
                months="".join("+" if x > 0 else "-" for x in ms))


def main():
    H = pd.read_parquet(D3 / "hourly.parquet")
    H = crowd_hat(H)
    H.to_parquet(D3 / "hourly_chat.parquet")
    recs = pickle.load(open(D3 / "hours_ext.pkl", "rb"))
    t = pd.DatetimeIndex([r["t"] for r in recs])
    F = H.reindex(t)
    s = np.array([r["s"] for r in recs])
    have = F.chat.notna().to_numpy()
    print(f"re-clear hours {len(recs)}, with Ĉ {have.sum()} ({pd.Series(t[have].floor('D')).nunique()} days)")
    # Ĉ quality on the re-clear hours
    ok = F.dropna(subset=["chat", "crowd"])
    for lab, m in [("hist", ok.index < HOLD), ("hold", ok.index >= HOLD)]:
        o = ok[m]
        print(f" Ĉ {lab}: corr(Ĉ,crowd) {o.chat.corr(o.crowd):+.2f}  corr(Ĉ⊥, crowd−bŜ) "
              f"{o.cperp.corr(o.crowd - np.polyval(np.polyfit(o.s, o.crowd, 1), o.s)):+.2f}  mean κ_wf {o.kwf.mean():.4f}")
    chat = F.chat.fillna(0).to_numpy()
    cperp = F.cperp.fillna(0).to_numpy()
    clagp = F.clag_perp.fillna(0).to_numpy()
    cday = F.chat.groupby(t.floor("D")).transform("mean").fillna(0).to_numpy()
    kwf = F.kwf.fillna(0).to_numpy()
    agree = np.sign(cperp) == np.sign(s)
    # hour-shape-only crowding: Ĉ⊥ minus its day mean
    cpw = cperp - pd.Series(cperp, index=t).groupby(t.floor("D")).transform("mean").to_numpy()
    agree_w = np.sign(cpw) == np.sign(s)
    cands = {
        "A full κ20": dict(s=s - K20 * chat),
        "B perp κ20": dict(s=s - K20 * cperp),
        "C level κ20": dict(s=s - K20 * cday),
        "D perp κ_wf": dict(s=s - kwf * cperp),
        "E uncrowded q×1.4/0.7": dict(s=s, m=np.where(agree, 0.7, 1.4)),
        "fixA/2 full κ20/2": dict(s=s - K20 / 2 * chat),
        "fixB/2 perp κ20/2": dict(s=s - K20 / 2 * cperp),
        "fixB lag-only perp κ20": dict(s=s - K20 * clagp),
        "fixC/2 level κ20/2": dict(s=s - K20 / 2 * cday),
        "fixE shape-only q×1.4/0.7": dict(s=s, m=np.where(agree_w, 0.7, 1.4)),
        "fixE mild q×1.2/0.85": dict(s=s, m=np.where(agree, 0.85, 1.2)),
    }
    rows = []
    for cap in (180.0, 60.0):
        base = reclear(recs, s, cap)
        bd = pd.Series(base[have], index=t[have]).groupby(t[have].floor("D")).sum()
        bd = bd[bd.index >= bd.index.min()]
        print(f"\ncap {cap:.0f} baseline: hist {bd[bd.index < HOLD].mean():+.0f} €/d, hold {bd[bd.index >= HOLD].mean():+.0f} €/d")
        for nm, c in cands.items():
            sv = np.where(have, c["s"], s)
            m = None if "m" not in c else np.where(have, c["m"], 1.0)
            p = reclear(recs, sv, cap, m)
            dd = pd.Series((p - base)[have], index=t[have]).groupby(t[have].floor("D")).sum()
            h1, h2 = stats(dd[dd.index < HOLD]), stats(dd[dd.index >= HOLD])
            z = (h1["t"] + h2["t"]) / np.sqrt(2)
            rows.append(dict(cap=cap, cand=nm, hist=h1["mean"], t_hist=h1["t"], ex5_hist=h1["ex5"], th1=h1["t_h1"],
                             th2=h1["t_h2"], months=h1["months"], hold=h2["mean"], t_hold=h2["t"], ex5_hold=h2["ex5"],
                             n_hist=h1["n"], n_hold=h2["n"], z=z))
            print(f" {nm:28s} hist {h1['mean']:+7.0f} (t {h1['t']:+.2f}, ex5 {h1['ex5']/1e3:+.0f}k, halves {h1['t_h1']:+.1f}/{h1['t_h2']:+.1f}, {h1['months']})"
                  f" | hold {h2['mean']:+7.0f} (t {h2['t']:+.2f}, ex5 {h2['ex5']/1e3:+.0f}k) z {z:+.2f}")
    pd.DataFrame(rows).to_csv(D3 / "candidates.csv", index=False)

    # diagnostic: edge of Ŝ by predicted crowding (hours 06–23, re-clear hours)
    print("\n== edge y·sign(Ŝ) €/MWh by Ĉ⊥ agreement (gate-legal), 60 MW re-clear hours")
    y = F.spread.to_numpy()
    e = y * np.sign(s)
    for lab, m in [("hist", t < HOLD), ("hold", t >= HOLD)]:
        mm = m & have
        q = pd.qcut(cperp[mm] * np.sign(s[mm]), 4, labels=["Q1 against", "Q2", "Q3", "Q4 with"])
        g = pd.Series(e[mm]).groupby(q, observed=True).agg(["mean", "count", "sem"])
        print(f" {lab}: " + "  ".join(f"{i} {r['mean']:+.2f}±{r['sem']:.2f}" for i, r in g.iterrows()))


if __name__ == "__main__":
    main()
