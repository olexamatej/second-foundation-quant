"""Test minimal concrete fixes to bot/ on full walk-forward (2023-02..2024-12) at 20/60/180 MW,
plus paired daily t-stats vs base_v2rb and quick check of live_replay March data if present.

Usage:
  nice -n 19 .venv/bin/python research/spring_check/test_fixes.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from bot import _v1_core as v1  # noqa: E402
from bot import _v2_core as core  # noqa: E402
from bot import backtest as bk  # noqa: E402
from bot import strategy_v2 as v2  # noqa: E402
from bot._v1_backtest import load_curves  # noqa: E402
from bot._v2_backtest import clear_book  # noqa: E402
from bot.impact import REALISED_K_IMBALANCE  # noqa: E402

OUT = Path(__file__).parent


def tstat(x: pd.Series) -> float:
    return float(x.mean() / x.std(ddof=1) * np.sqrt(len(x))) if len(x) > 1 and x.std() > 0 else 0.0


def compute_split_drift(df: pd.DataFrame, k: float = 0.5, hl: float = 10.0, min_days: int = 5, cap: float = 15.0) -> np.ndarray:
    """Leak-free EWMA drift shift computed separately for solar window (09-15 UTC) and non-solar hours (rest).
    Uses only settled days <= D-2 (exact same mask as bot/_v2rb_core.py)."""
    d = df.copy()
    d["day_dt"] = pd.to_datetime(d["day"], utc=True)
    d["is_mid"] = d["hour"].between(9, 15)
    d["resid"] = d["spread"] - d["s_v2r"]

    # Daily mean residual per block
    mid_g = d[d["is_mid"]].dropna(subset=["resid"]).groupby("day_dt")["resid"].agg(["mean", "count"])
    mid_r = mid_g.loc[mid_g["count"] >= 5, "mean"]

    off_g = d[~d["is_mid"]].dropna(subset=["resid"]).groupby("day_dt")["resid"].agg(["mean", "count"])
    off_r = off_g.loc[off_g["count"] >= 14, "mean"]

    def ewma_for_day(series: pd.Series, day_dt: pd.Timestamp) -> float:
        last = day_dt - pd.Timedelta(days=1)  # strictly < D-1 => days <= D-2
        sub = series[(series.index < last) & (series.index >= last - pd.Timedelta(days=120))]
        if len(sub) < min_days:
            return 0.0
        age = ((day_dt - sub.index) / pd.Timedelta(days=1)).to_numpy(float)
        w = 0.5 ** (age / hl)
        return float(np.clip(k * np.sum(w * sub.to_numpy()) / np.sum(w), -cap, cap))

    uniq_days = d["day_dt"].unique()
    mid_map = {dd: ewma_for_day(mid_r, dd) for dd in uniq_days}
    off_map = {dd: ewma_for_day(off_r, dd) for dd in uniq_days}

    shifts = np.where(d["is_mid"], d["day_dt"].map(mid_map), d["day_dt"].map(off_map))
    return shifts.astype(float)


def main() -> None:
    archive = bk.newest_archive(bk.DEFAULT_HISTORY)
    curves = load_curves(archive)

    for tag, fname in [("WITH FEEDS", "wf_v2rb_feeds.parquet"), ("WITHOUT FEEDS", "wf_v2rb_nofeeds.parquet")]:
        df = pd.read_parquet(OUT / fname)
        df = df[df["ym"] >= "2023-02"].reset_index(drop=True)
        mid = df["hour"].between(9, 15).to_numpy()
        scf = np.clip(df["solar_cf"].to_numpy(float), 0.0, 1.0)

        s_base = df["s_hat"].to_numpy(float)
        s_v2r = df["s_v2r"].to_numpy(float)
        sh_split_15 = compute_split_drift(df, k=0.5, hl=10.0, cap=15.0)
        sh_split_25 = compute_split_drift(df, k=0.5, hl=10.0, cap=25.0)
        sh_split_k7 = compute_split_drift(df, k=0.7, hl=10.0, cap=20.0)
        s_split15 = s_v2r + sh_split_15
        s_split25 = s_v2r + sh_split_25
        s_splitk7 = s_v2r + sh_split_k7

        variants = {
            "base_v2rb": s_base,
            "midday_x0.7": np.where(mid, s_base * 0.7, s_base),
            "midday_x0.6": np.where(mid, s_base * 0.6, s_base),
            "scf_damp_a1": s_base / (1.0 + 1.0 * scf),
            "split_drift_15": s_split15,
            "split_drift_25": s_split25,
            "split_drift_k7": s_splitk7,
            "split15_mid0.7": np.where(mid, s_split15 * 0.7, s_split15),
            "split25_mid0.7": np.where(mid, s_split25 * 0.7, s_split25),
            "split15_scf1": s_split15 / (1.0 + 1.0 * scf),
        }

        print(f"\n==================== {tag} (2023-02..2024-12) ====================")
        # Signal quality metrics (corr, slope, MAE) in All, Spring, Spring 09-15 UTC, 2024-03, 2024-06
        sig_rows = []
        spr = df["month"].isin([3, 4, 5, 6]).to_numpy()
        spmid = spr & mid
        m2403 = (df["ym"] == "2024-03").to_numpy()
        m2406 = (df["ym"] == "2024-06").to_numpy()
        y = df["spread"].to_numpy(float)
        for vname, s_arr in variants.items():
            def c_sl(mask):
                a_, b_ = s_arr[mask], y[mask]
                ok = np.isfinite(a_) & np.isfinite(b_)
                a_, b_ = a_[ok], b_[ok]
                c = float(np.corrcoef(a_, b_)[0, 1]) if a_.std() > 0 else np.nan
                sl = float(np.cov(a_, b_, ddof=0)[0, 1] / np.var(a_)) if np.var(a_) > 1e-9 else np.nan
                mae = float(np.mean(np.abs(a_ - b_)))
                return round(c, 3), round(sl, 2), round(mae, 2)
            c_all, sl_all, mae_all = c_sl(np.ones(len(df), bool))
            c_sp, sl_sp, mae_sp = c_sl(spr)
            c_sm, sl_sm, mae_sm = c_sl(spmid)
            c_03, _, _ = c_sl(m2403)
            c_06, _, _ = c_sl(m2406)
            sig_rows.append({"variant": vname, "corr_all": c_all, "sl_all": sl_all, "mae_all": mae_all,
                             "corr_spr": c_sp, "sl_spr": sl_sp, "corr_spmid": c_sm, "sl_spmid": sl_sm, "mae_spmid": mae_sm,
                             "c_2403": c_03, "c_2406": c_06})
        print(pd.DataFrame(sig_rows).to_string(index=False))

        # Backtest PnL + paired daily t-stat vs base_v2rb at 20, 60, 180 MW
        for L in (20.0, 60.0, 180.0):
            daily_pnls = {}
            rows = []
            for vname, s_arr in variants.items():
                pnls = np.zeros(len(df))
                for i, r in enumerate(df.itertuples(index=False)):
                    sf = float(s_arr[i])
                    if not (np.isfinite(sf) and np.isfinite(r.d_hat)):
                        continue
                    cv = curves.get(r.delivery_utc)
                    if cv is None or not np.isfinite(r.realised):
                        continue
                    lad = v2.ladder(sf, r.d_hat + r.d_bias, L, 1, -500.0, 1200.0)
                    if not lad:
                        continue
                    base, p, fills = clear_book(*cv, lad)
                    net = float(sum(f * (1.0 if o[0] == "buy" else -1.0) for f, o in zip(fills, lad)))
                    da_eff = r.da + (p - base)
                    real_eff = r.realised - REALISED_K_IMBALANCE * net
                    pnls[i] = net * (real_eff - da_eff)
                d_ser = pd.Series(pnls, index=df["day"]).groupby(level=0).sum()
                daily_pnls[vname] = d_ser
                diff = d_ser - daily_pnls["base_v2rb"]
                d_spr = pd.Series(pnls[spr], index=df["day"].to_numpy()[spr]).groupby(level=0).sum()
                if vname == "base_v2rb":
                    base_spr_d = d_spr
                diff_spr = d_spr - base_spr_d
                w1 = np.sort(pnls)[:max(1, int(round(0.01 * len(pnls))))].sum()
                sh = float(d_ser.mean() / d_ser.std(ddof=1) * np.sqrt(365))
                rows.append({
                    "variant": vname,
                    "all_pnl": round(pnls.sum()),
                    "diff_all": round(diff.sum()),
                    "t_all": round(tstat(diff), 2),
                    "spr_pnl": round(pnls[spr].sum()),
                    "diff_spr": round(diff_spr.sum()),
                    "t_spr": round(tstat(diff_spr), 2),
                    "spmid_pnl": round(pnls[spmid].sum()),
                    "w1pct": round(w1),
                    "sharpe": round(sh, 2),
                })
            print(f"\n  [{tag} @ {int(L)} MW]")
            print(pd.DataFrame(rows).to_string(index=False))

    # Also check what dates exist in research/lag1m/out/live_replay.parquet (read-only)
    lr_path = ROOT / "research/lag1m/out/live_replay.parquet"
    if lr_path.exists():
        lr = pd.read_parquet(lr_path)
        print(f"\n[info] live_replay dates: {lr['day'].min()}..{lr['day'].max()}, variants={lr['variant'].unique().tolist()}")
        v2rb_lr = lr[(lr["variant"] == "v2rb") & (lr["mw"] == 20.0)].copy()
        v2rb_lr["ym"] = v2rb_lr["day"].str[:7]
        for ym, g in v2rb_lr.groupby("ym"):
            mid_g = g[g["hour"].between(9, 15)]
            off_g = g[~g["hour"].between(9, 15)]
            print(f"  live {ym} ({g['day'].nunique()}d): all pnl={g['pnl'].sum():+,.0f} corr={np.corrcoef(g['s_hat'], g['spread'])[0,1]:+.3f} | "
                  f"09-15 pnl={mid_g['pnl'].sum():+,.0f} corr={np.corrcoef(mid_g['s_hat'], mid_g['spread'])[0,1]:+.3f} | "
                  f"rest pnl={off_g['pnl'].sum():+,.0f} corr={np.corrcoef(off_g['s_hat'], off_g['spread'])[0,1]:+.3f}")


if __name__ == "__main__":
    main()
