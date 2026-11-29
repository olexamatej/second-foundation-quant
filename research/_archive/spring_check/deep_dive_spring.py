"""Deep-dive decomposition of Spring (Mar-Jun) & 2024-03 / 2023-06 / 2023-05 / 2024-06 calibration failures,
plus offline counterfactual test of minimal concrete fixes to bot/.

Usage:
  nice -n 19 .venv/bin/python research/spring_check/deep_dive_spring.py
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
from bot import _v2r_core as core_r  # noqa: E402
from bot import backtest as bk  # noqa: E402
from bot import strategy_v2 as v2  # noqa: E402
from bot._v1_backtest import load_curves  # noqa: E402
from bot._v2_backtest import clear_book  # noqa: E402
from bot.impact import REALISED_K_IMBALANCE  # noqa: E402

OUT = Path(__file__).parent


def decompose_v2_components(extras: bool) -> pd.DataFrame:
    """Walk-forward daily refit decomposing s_v2 into exact additive feature-group contributions."""
    a = core.training_arrays()
    t_arr = a["t"]
    t_dt = pd.DatetimeIndex(pd.to_datetime(t_arr, utc=True))
    cols_I = [i for i, n in enumerate(a["I_names"]) if extras or n not in core.EXTRA_COLS]
    I_sub = a["I"][:, cols_I]
    F_all = a["F"]
    F_names = a["F_names"]
    E_all = a["E"]
    s_all = a["s"]

    # Group indices in F_names
    def idx_where(pred):
        return [i for i, n in enumerate(F_names) if pred(n)]

    groups = {
        "g_hour_wknd": idx_where(lambda n: (n.startswith("h") and n[1:].isdigit()) or n == "weekend"),
        "g_margin_rl": idx_where(lambda n: n in ("margin", "margin2", "rl")),
        "g_solar_cf": idx_where(lambda n: n == "solar_cf"),
        "g_wind_cf": idx_where(lambda n: n == "wind_cf"),
        "g_solar_dev": idx_where(lambda n: n.startswith("solar_forecaster")),
        "g_solar_disp": idx_where(lambda n: n.startswith("solar_disp")),
        "g_wind_dev_disp": idx_where(lambda n: n.startswith("wind_forecaster") or n.startswith("wind_disp")),
        "g_load_dev_disp": idx_where(lambda n: n.startswith("load_forecaster") or n.startswith("load_disp")),
        "g_recent": idx_where(lambda n: n.startswith("recent_")),
    }

    days = t_dt.floor("D")
    uniq_days = days.unique().sort_values()
    rows = []
    for D in uniq_days:
        if D < pd.Timestamp("2023-02-01", tz="UTC"):
            continue
        gate = D - pd.Timedelta(hours=12)
        cutoff_ns = int(gate.value)
        tr = t_arr < cutoff_ns
        dmask = days == D
        I_tr, E_tr, F_tr, s_tr = I_sub[tr], E_all[tr], F_all[tr], s_all[tr]
        imb = [v1.ridge_fit(I_tr, E_tr[:, k], v2.LAM) for k in range(4)]
        c, *_ = np.linalg.lstsq(np.column_stack([np.ones(len(E_tr)), E_tr]), s_tr, rcond=None)
        s_struct_tr = c[0] + sum(c[k + 1] * v1.ridge_predict(m, I_tr) for k, m in enumerate(imb))
        final_m = v1.ridge_fit(np.column_stack([F_tr, s_struct_tr]), s_tr, v2.LAM)
        beta, mu, sd = final_m

        I_d, F_d = I_sub[dmask], F_all[dmask]
        e_hat_d = [v1.ridge_predict(m, I_d) for m in imb]
        s_struct_d = c[0] + sum(c[k + 1] * e_hat_d[k] for k in range(4))
        X_d = np.column_stack([F_d, s_struct_d])
        Z_d = (X_d - mu) / sd
        contrib = Z_d * beta  # exact additive decomposition: contrib.sum(1) == s_v2

        w_ss = beta[-1] / sd[-1]
        for j, t in enumerate(t_dt[dmask]):
            rec = {
                "delivery_utc": t, "ym": t.strftime("%Y-%m"), "month": t.month, "hour": t.hour,
                "spread": float(s_all[dmask][j]),
                "s_v2": float(contrib[j].sum()),
                "g_s_struct": float(contrib[j, -1]),
                "ss_solar": float(w_ss * c[1] * e_hat_d[0][j]),
                "ss_wind": float(w_ss * c[2] * e_hat_d[1][j]),
                "ss_load": float(w_ss * c[3] * e_hat_d[2][j]),
                "ss_thermal": float(w_ss * c[4] * e_hat_d[3][j]),
                "e_solar_hat": float(e_hat_d[0][j]),
                "e_solar_act": float(E_all[dmask][j, 0]),
                "e_wind_hat": float(e_hat_d[1][j]),
                "e_wind_act": float(E_all[dmask][j, 1]),
                "e_load_hat": float(e_hat_d[2][j]),
                "e_load_act": float(E_all[dmask][j, 2]),
                "e_therm_hat": float(e_hat_d[3][j]),
                "e_therm_act": float(E_all[dmask][j, 3]),
            }
            for gname, gidx in groups.items():
                rec[gname] = float(contrib[j, gidx].sum())
            rows.append(rec)
    return pd.DataFrame(rows)


def print_decomp(dec: pd.DataFrame, title: str) -> None:
    print(f"\n================ {title} ================")
    comp_cols = ["g_s_struct", "ss_solar", "ss_wind", "ss_load", "ss_thermal",
                 "g_hour_wknd", "g_margin_rl", "g_solar_cf", "g_wind_cf",
                 "g_solar_dev", "g_solar_disp", "g_wind_dev_disp", "g_load_dev_disp", "g_recent"]

    slices = [
        ("ALL 2023-02..2024-12", pd.Series(True, index=dec.index)),
        ("Spring(Mar-Jun) ALL hrs", dec["month"].isin([3, 4, 5, 6])),
        ("Spring(Mar-Jun) 09-15 UTC", dec["month"].isin([3, 4, 5, 6]) & dec["hour"].between(9, 15)),
        ("Non-Spring 09-15 UTC", (~dec["month"].isin([3, 4, 5, 6])) & dec["hour"].between(9, 15)),
        ("2024-03 ALL hrs", dec["ym"] == "2024-03"),
        ("2024-03 09-15 UTC", (dec["ym"] == "2024-03") & dec["hour"].between(9, 15)),
        ("2023-06 ALL hrs", dec["ym"] == "2023-06"),
        ("2023-06 09-15 UTC", (dec["ym"] == "2023-06") & dec["hour"].between(9, 15)),
        ("2023-05 ALL hrs", dec["ym"] == "2023-05"),
        ("2024-06 09-15 UTC", (dec["ym"] == "2024-06") & dec["hour"].between(9, 15)),
    ]
    for sname, m in slices:
        g = dec[m]
        y = g["spread"].to_numpy()
        sh = g["s_v2"].to_numpy()
        c_all = np.corrcoef(sh, y)[0, 1]
        print(f"\n-- {sname} (n={len(g)}, corr(s_v2, S)={c_all:+.3f}, mean_S={y.mean():+.1f}, mean_sv2={sh.mean():+.1f}, sd_sv2={sh.std():.1f}) --")
        rlist = []
        for col in comp_cols:
            x = g[col].to_numpy()
            cc = np.corrcoef(x, y)[0, 1] if x.std() > 1e-9 else np.nan
            # Contribution to Cov(s_v2, S) and Var(s_v2)
            cov_y = float(np.cov(x, y, ddof=0)[0, 1])
            cov_sh = float(np.cov(x, sh, ddof=0)[0, 1])
            rlist.append({"comp": col, "mean": round(x.mean(), 2), "sd": round(x.std(), 2),
                          "corr_S": round(cc, 3), "cov(x,S)": round(cov_y, 1), "cov(x,sv2)": round(cov_sh, 1)})
        print(pd.DataFrame(rlist).to_string(index=False))

        # Also imbalance prediction accuracy per tech
        trows = []
        for tech in ("solar", "wind", "load", "therm"):
            eh = g[f"e_{tech}_hat"].to_numpy()
            ea = g[f"e_{tech}_act"].to_numpy()
            c_e = np.corrcoef(eh, ea)[0, 1] if eh.std() > 1e-9 and ea.std() > 1e-9 else np.nan
            sl_e = np.cov(eh, ea, ddof=0)[0, 1] / np.var(eh) if np.var(eh) > 1e-9 else np.nan
            trows.append({"tech": tech, "mean_hat": round(eh.mean(), 3), "mean_act": round(ea.mean(), 3),
                          "sd_hat": round(eh.std(), 3), "sd_act": round(ea.std(), 3),
                          "corr": round(c_e, 3), "slope": round(sl_e, 2)})
        print("  Imbalance (GW) forecast vs actual:")
        print(pd.DataFrame(trows).to_string(index=False))


def test_minimal_fixes() -> None:
    """Evaluate minimal concrete changes to bot/ on walk-forward 2023-02..2024-12 (both feeds & nofeeds) @ 20/60/180 MW."""
    print("\n" + "=" * 110)
    print("COUNTERFACTUAL TESTS OF MINIMAL FIXES ON FULL WALK-FORWARD (2023-02..2024-12)")
    print("=" * 110)
    df_f = pd.read_parquet(OUT / "wf_v2rb_feeds.parquet")
    df_nf = pd.read_parquet(OUT / "wf_v2rb_nofeeds.parquet")

    # Also check rolling vs expanding window & seasonal shrinkage & midday cap/shrinkage!
    # First: check pure signal-level counterfactuals on the existing wf_v2rb_feeds / wf_v2rb_nofeeds
    # (1) Does scaling down s_hat in 09-15 UTC or when solar_da/solar_cf is high help?
    # (2) Does rolling training window (e.g. 90d / 180d / 365d) vs expanding help or hurt?
    # (3) Does dampening v2rb drift / lag1 / midday s_hat help?
    # Let's test (A) recency/rolling training window in _v2_core.fitted, and (B) midday/solar_cf damping in ladder/sizing!
    archive = bk.newest_archive(bk.DEFAULT_HISTORY)
    prices = bk.load_prices(archive).set_index("delivery_utc")
    curves = load_curves(archive)

    def eval_shat(df_base: pd.DataFrame, s_new: np.ndarray, label: str, limits=(20.0, 60.0, 180.0)) -> dict:
        d = df_base[df_base["ym"] >= "2023-02"].copy()
        s_arr = s_new[df_base["ym"] >= "2023-02"]
        res = {"variant": label}
        for L in limits:
            pnls = np.zeros(len(d))
            for i, r in enumerate(d.itertuples(index=False)):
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
            d_tmp = d.assign(p=pnls)
            spr = d_tmp["month"].isin([3, 4, 5, 6])
            spr_mid = spr & d_tmp["hour"].between(9, 15)
            daily = d_tmp.groupby("day")["p"].sum()
            sh = float(daily.mean() / daily.std(ddof=1) * np.sqrt(365)) if daily.std() > 0 else 0.0
            res[f"all_{int(L)}"] = round(pnls.sum())
            res[f"spr_{int(L)}"] = round(pnls[spr].sum())
            res[f"spmid_{int(L)}"] = round(pnls[spr_mid].sum())
            res[f"w1pct_{int(L)}"] = round(np.sort(pnls)[:max(1, int(round(0.01 * len(pnls))))].sum())
            res[f"sh_{int(L)}"] = round(sh, 2)
        return res

    for tag, df in [("WITH FEEDS", df_f), ("WITHOUT FEEDS", df_nf)]:
        print(f"\n--- Sizing / Midday Shrinkage Tests [{tag}] (post-warmup 2023-02..2024-12) ---")
        rows = []
        s0 = df["s_hat"].to_numpy(float)
        rows.append(eval_shat(df, s0, "base_v2rb"))
        # Shrink s_hat in 09-15 UTC (or proportional to solar_cf)
        mid = df["hour"].between(9, 15).to_numpy()
        for mult in (0.7, 0.5, 0.3, 0.0):
            s1 = np.where(mid, s0 * mult, s0)
            rows.append(eval_shat(df, s1, f"midday_x{mult}"))
        # Shrink s_hat by 1 / (1 + alpha * solar_cf)
        scf = np.clip(df["solar_cf"].to_numpy(float), 0.0, 1.0)
        for alpha in (1.0, 2.0, 3.0):
            rows.append(eval_shat(df, s0 / (1.0 + alpha * scf), f"scf_damp_a{alpha:g}"))
        # Variance-adjusted sizing: trade only when |s_hat| > T in daytime (or all day)
        for T in (10.0, 15.0, 20.0):
            s1 = np.where(mid & (np.abs(s0) < T), 0.0, s0)
            rows.append(eval_shat(df, s1, f"mid_thr{int(T)}"))
        # Also compare v2 vs v2r vs v2rb (does v2rb drift shift hurt in spring?)
        rows.append(eval_shat(df, df["s_v2r"].to_numpy(float), "v2r_no_drift"))
        rows.append(eval_shat(df, df["s_v2"].to_numpy(float), "v2_no_lag1_drift"))
        print(pd.DataFrame(rows).to_string(index=False))


def main() -> None:
    pd.set_option("display.width", 260)
    pd.set_option("display.max_columns", 30)
    dec_f = decompose_v2_components(True)
    dec_nf = decompose_v2_components(False)
    print_decomp(dec_f, "DECOMPOSITION WITH FEEDS (extras=True)")
    print_decomp(dec_nf, "DECOMPOSITION WITHOUT FEEDS (extras=False)")
    test_minimal_fixes()


if __name__ == "__main__":
    main()
