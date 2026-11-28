"""Reverse-engineered realised (settlement) price model + live error decomposition, with --self-check.

  uv run python -I research/sim_realised/realised_model.py --self-check     # PASS/FAIL vs known truth
  uv run python -I research/sim_realised/realised_model.py fit              # history: coefficients, R2, tiers
  uv run python -I research/sim_realised/realised_model.py decompose        # live: Ŝ error = fundamentals + mapping

Inputs (built by build.py, live_frame.py, curve_term/backtest scripts; not committed): out/hist15.parquet,
out/reclear_h.parquet, out/live_h.parquet, out/summary_hist.csv.
Model (hourly, zero-team): spread = bS*dS + bW*dW + bL*dL + bT*dT + c (+ B*re-clear move), d* = realised - DA view.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

OUT = Path(__file__).resolve().parent / "out"
DISCOVERY = {"dS": -0.0195, "dW": -0.0191, "dL": 0.0211, "dT": -0.0100}   # research/discovery.md §2 (15 min fit)
TIERS = (14.74342, 23.41641, 34.64752, 47.94733)


# ---------- pure ----------
def ols(X: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Coefficients (last = intercept), residuals, t-stats."""
    A = np.column_stack([X, np.ones(len(y))])
    b, *_ = np.linalg.lstsq(A, y, rcond=None)
    r = y - A @ b
    s2 = (r ** 2).sum() / max(1, len(y) - A.shape[1])
    se = np.sqrt(np.diag(s2 * np.linalg.pinv(A.T @ A)))
    return b, r, b / se


def r2(y: np.ndarray, r: np.ndarray) -> float:
    return float(1 - np.var(r) / np.var(y))


def hourly_deltas(f15: pd.DataFrame) -> pd.DataFrame:
    g = f15.assign(dS=f15.solar_mw - f15.solar_da_h, dW=f15.wind_mw - f15.wind_da_h,
                   dL=f15.demand_mw - f15.load_da_h, dT=f15.thermal_available_mw - f15.thermal_ann)
    return g.groupby("hour_utc")[["dS", "dW", "dL", "dT", "spread_eur_mwh"]].mean()


def fit_mapping(h: pd.DataFrame, y: str = "spread_eur_mwh") -> dict:
    b, r, t = ols(h[["dS", "dW", "dL", "dT"]].to_numpy(), h[y].to_numpy())
    return {"coef": dict(zip(["dS", "dW", "dL", "dT", "c"], b)), "r2": r2(h[y].to_numpy(), r), "rmse": float(r.std())}


def apply_mapping(coef: dict, df: pd.DataFrame) -> np.ndarray:
    return sum(coef[k] * df[k].to_numpy() for k in ("dS", "dW", "dL", "dT")) + coef["c"]


def decompose(sp: np.ndarray, s_hat: np.ndarray, m: np.ndarray) -> dict:
    """Ŝ error e = sp − Ŝ = (M − Ŝ) [fundamentals forecast] + (sp − M) [mapping]; variance shares."""
    e, F, eps = sp - s_hat, m - s_hat, sp - m
    v = e.var()
    return {"sd_e": float(np.sqrt(v)), "share_fund": float(F.var() / v), "share_map": float(eps.var() / v),
            "share_cov": float(2 * np.cov(F, eps, ddof=0)[0, 1] / v), "bias_fund": float(F.mean()), "bias_map": float(eps.mean())}


def tier_counts(spread: pd.Series) -> dict:
    a = spread.abs()
    return {t: int(((a - t).abs() < 1e-4).sum()) for t in TIERS}


# ---------- checks ----------
def check(name: str, ok: bool, detail: str, results: list) -> None:
    results.append(ok)
    print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}")


def self_check() -> int:
    res: list[bool] = []
    # 1 synthetic known truth: recover planted coefficients
    rng = np.random.default_rng(0)
    n = 20000
    syn = pd.DataFrame({k: rng.normal(0, 1500, n) for k in ("dS", "dW", "dL", "dT")})
    syn["spread_eur_mwh"] = apply_mapping({**DISCOVERY, "c": -0.8}, syn) + rng.normal(0, 13, n)
    fm = fit_mapping(syn)
    err = max(abs(fm["coef"][k] - DISCOVERY[k]) for k in DISCOVERY)
    check("synthetic recovery", err < 3e-4, f"max |coef err| {err:.2e}", res)
    e_syn = decompose(syn.spread_eur_mwh.to_numpy(), apply_mapping({**DISCOVERY, "c": -0.8}, syn) * 0.0,
                      apply_mapping({**DISCOVERY, "c": -0.8}, syn))
    check("synthetic decomposition sums to 1", abs(e_syn["share_fund"] + e_syn["share_map"] + e_syn["share_cov"] - 1) < 1e-9,
          f"{e_syn['share_fund']:.3f}+{e_syn['share_map']:.3f}+{e_syn['share_cov']:.3f}", res)
    # 2 history vs discovery.md
    f15 = pd.read_parquet(OUT / "hist15.parquet").dropna(subset=["realised_price_eur_mwh"])
    h = hourly_deltas(f15)
    fm = fit_mapping(h)
    err = max(abs(fm["coef"][k] - DISCOVERY[k]) for k in DISCOVERY)
    check("history hourly mapping = discovery.md", err < 1.5e-3 and 0.925 < fm["r2"] < 0.935,
          f"R2 {fm['r2']:.4f} (known 0.930), max |coef − discovery| {err:.4f}", res)
    # 3 tiers
    tc = tier_counts(f15.spread_eur_mwh)
    check("discrete settlement tiers present", tc[TIERS[0]] > 2500 and tc[TIERS[1]] > 400, f"{tc}", res)
    # 4 curve term improves the hindsight mapping
    R = pd.read_parquet(OUT / "reclear_h.parquet")
    y = R.sp.to_numpy()
    _, r0, _ = ols(R[["short"]].to_numpy(), y)
    _, r1, t1 = ols(np.column_stack([R.short, R.p_short - R.p0]), y)
    check("curve re-clear term adds structure", r1.std() < r0.std() - 1.5 and t1[1] > 20,
          f"rmse {r0.std():.2f} -> {r1.std():.2f}, t(curve) {t1[1]:.0f}", res)
    # 5 gate engine sanity: base matches thermal_feeds/capture_gap baseline (v2rs hist 180 MW ≈ 31.0k €/d)
    sp = OUT / "summary_hist.csv"
    if sp.exists():
        s = pd.read_csv(sp)
        base = float(s.loc[(s.MW == 180) & (s.variant == "base"), "base_eur_d"].iloc[0])
        check("gate engine base = thermal_feeds baseline", abs(base - 31043.8) < 50, f"{base:.1f} vs 31043.8", res)
    # 6 live: mapping unchanged, Ŝ-correlated crowd residual, decomposition
    lp = OUT / "live_h.parquet"
    if lp.exists():
        L = pd.read_parquet(lp)
        fl = fit_mapping(L.rename(columns={"sp": "spread_eur_mwh"}))
        check("live mapping R2 ≈ history", abs(fl["r2"] - fm["r2"]) < 0.01, f"live {fl['r2']:.4f} vs hist {fm['r2']:.4f}", res)
        S = L.dropna(subset=["s_hat"])
        m = apply_mapping(fm["coef"], S)
        b, _, t = ols(S[["s_hat"]].to_numpy(), S.sp.to_numpy() - m)
        check("live mapping residual anti-correlated with Ŝ (crowd)", b[0] < -0.1 and t[0] < -5, f"slope {b[0]:.3f}, t {t[0]:.1f}", res)
        d = decompose(S.sp.to_numpy(), S.s_hat.to_numpy(), m)
        check("live Ŝ error dominated by fundamentals", d["share_fund"] > 0.85, f"fund {d['share_fund']:.1%}, map {d['share_map']:.1%}", res)
    ok = all(res)
    print(f"SELF-CHECK {'PASS' if ok else 'FAIL'} ({sum(res)}/{len(res)})")
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", nargs="?", choices=["fit", "decompose"], default="fit")
    ap.add_argument("--self-check", action="store_true")
    a = ap.parse_args()
    if a.self_check:
        return self_check()
    f15 = pd.read_parquet(OUT / "hist15.parquet").dropna(subset=["realised_price_eur_mwh"])
    fm = fit_mapping(hourly_deltas(f15))
    if a.cmd == "fit":
        print({k: round(v, 5) for k, v in fm["coef"].items()}, f"R2 {fm['r2']:.4f} rmse {fm['rmse']:.2f}")
        print("tiers", tier_counts(f15.spread_eur_mwh))
    else:
        S = pd.read_parquet(OUT / "live_h.parquet").dropna(subset=["s_hat"])
        print({k: round(v, 3) for k, v in decompose(S.sp.to_numpy(), S.s_hat.to_numpy(), apply_mapping(fm["coef"], S)).items()})
    return 0


if __name__ == "__main__":
    sys.exit(main())
