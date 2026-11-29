"""dayside3_cap P5: cap/field-volume-aware impact price shift on the current bot, re-cleared on released curves.

  nice .venv/bin/python -I research/dayside3_cap/fix_eval.py > research/dayside3_cap/out_fix.txt
Pre-registered in README (P5 + addendum). Frozen from the 20 MW era: K̂, φ(Ŝ). Nothing fitted on 60 MW data.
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

D = ROOT / "data/dayside3_cap"
LO, HI = -500.0, 4000.0
BETA = 0.10
K_SELF = 0.0195
K_HOUR, K_DAY = 0.0283, 0.0397  # €/MWh per MW, 20 MW era (out_causal.txt P4 / P4b)
FRESH = "2026-08-26"


def phi_20() -> tuple[float, float, float, float]:
    """crowd/cap = a + b·Ŝ on the 20 MW era (hours 06–23), with 1/99 % clip of crowd/cap."""
    H = pd.read_parquet(D / "hourly.parquet")
    cr = pd.read_parquet(D / "crowd.parquet")
    x = H[(H.era == "20") & (H.hour >= 6)].join(cr[["crowd"]], how="inner").dropna(subset=["S", "crowd"])
    y = x.crowd / 20.0
    b, a = np.polyfit(x.S, y, 1)
    lo, hi = np.percentile(y, [1, 99])
    print(f"φ (20 MW, n {len(x)} h): crowd/cap = {a:+.3f} + {b:+.4f}·Ŝ, clip [{lo:+.2f}, {hi:+.2f}]")
    return a, b, lo, hi


def beta_book(s, d, cap, shift=0.0):
    """bot/strategy.beta_ladder (β = 0.10, WEAK_S 13) with every limit moved by −shift (shift in €/MWh)."""
    if not np.isfinite(s) or s == 0:
        return []
    q = min(cap, BETA * abs(s) / (2 * v2.K_REAL))
    na = 5
    off = rs.WEAK_OFF if abs(s) < 13.0 else rs.OFF
    out = rs._tranches(s, d - shift, q * rs.FRAC, na, LO, HI, off)
    out += rs._tranches(s, d - shift, q * (1 - rs.FRAC), 5, LO, HI, 0.0)
    return out


def hac_t(x):
    x = np.asarray(x, float)
    n = len(x)
    L = int(np.floor(4 * (n / 100.0) ** (2.0 / 9.0)))
    e = x - x.mean()
    v = e @ e / n + 2 * sum((1 - l / (L + 1)) * (e[l:] @ e[:-l]) / n for l in range(1, L + 1))
    return float(x.mean() / np.sqrt(v / n)) if v > 0 else np.nan


def run(recs, cap, shifts):
    n = np.zeros(len(recs))
    pb = np.zeros(len(recs))
    for j, r in enumerate(recs):
        bk = beta_book(r["s"], r["d"], cap, shifts[j])
        if not bk:
            continue
        _, p_, fb = clear_book(r["p"], r["S"], r["D"], bk)
        n[j] = sum(f if o[0] == "buy" else -f for o, f in zip(bk, fb))
        pb[j] = p_
    real = np.array([r["real"] for r in recs])
    na = np.array([r["net_act"] for r in recs])
    return n * (real - K_SELF * (n - na) - pb), n


def stats(dd: pd.Series) -> str:
    if len(dd) < 5:
        return f"n {len(dd)}"
    ex5 = dd.drop(dd.nlargest(5).index).sum()
    mo = dd.groupby(dd.index.str[:7]).mean()
    h = len(dd) // 2
    t1, t2 = hac_t(dd.iloc[:h]), hac_t(dd.iloc[h:])
    return (f"n {len(dd):3d}  Δ {dd.mean():+7.0f} €/d  t {hac_t(dd):+5.2f}  ex5 {ex5 / 1e3:+7.1f}k  pos {(dd > 0).mean():.2f}  "
            f"halves t {t1:+.2f}/{t2:+.2f}  months +{(mo > 0).sum()}/−{(mo < 0).sum()}")


def main():
    recs = pickle.load(open(D / "recs.pkl", "rb"))
    a, b, lo, hi = phi_20()
    s = np.array([r["s"] for r in recs])
    capf = np.array([r["cap"] for r in recs])
    days = np.array([r["day"] for r in recs])
    era = np.where(days >= FRESH, "60f", np.where(capf >= 60, "60a", "20"))
    net_hat = capf * np.clip(a + b * s, lo, hi)
    net_dir = capf * np.clip(a + b * s, lo, hi) - capf * a
    I1 = K_HOUR * net_hat
    Iday = pd.Series(I1).groupby(days).transform("mean").to_numpy()
    print(f"hours {len(recs)}, days {len(set(days))}; eras {pd.Series(era).value_counts().to_dict()}")
    print(f"Î (F1) €/MWh: mean {I1.mean():+.2f} sd {I1.std():.2f}  p5/p95 {np.percentile(I1, 5):+.2f}/{np.percentile(I1, 95):+.2f}"
          f"  mean sign(Ŝ)·Î {np.mean(np.sign(s) * I1):+.2f}")
    variants = {"F1": I1, "F2": Iday, "F3": 0.5 * I1, "F4": K_HOUR * net_dir, "F1d": K_DAY * net_hat}
    for cap in (180.0, 60.0):
        base, nb = run(recs, cap, np.zeros(len(recs)))
        bd = pd.Series(base).groupby(days).sum()
        print(f"\n=== book cap {cap:g}: baseline (current bot β 0.10) by era")
        for e in ["60a", "60f"]:
            m = np.isin(bd.index, np.unique(days[era == e]))
            x = bd[m]
            print(f"  base {e}: n {len(x)} mean {x.mean():+.0f} €/d t {hac_t(x):+.2f}  mean|net| {np.abs(nb[era == e]).mean():.1f} MW")
        for name, sh in variants.items():
            alt, na_ = run(recs, cap, sh)
            dd = (pd.Series(alt).groupby(days).sum() - bd)
            print(f"  {name:4s}")
            for e in ["60a", "60f", "all60"]:
                es = np.unique(days[era == e]) if e != "all60" else np.unique(days[era != "20"])
                x = dd[dd.index.isin(es)]
                print(f"     {e:5s} {stats(x)}")
            # mechanics: change in fills
            print(f"     mean|net| {np.abs(na_).mean():.1f} vs {np.abs(nb).mean():.1f} MW; "
                  f"fill change on Ŝ>0 {np.mean(na_[s > 0] - nb[s > 0]):+.2f} MW, Ŝ<0 {np.mean(na_[s < 0] - nb[s < 0]):+.2f} MW")


if __name__ == "__main__":
    main()
