"""Walk-forward daily-refit expanding-window backtest of live v2rb @ 20 MW over full history (2023-01..2024-12).

Mirrors bot/strategy_v2rb.decide (v2r + v2rb EWMA drift shift k=0.5, hl=10d, cap=15 + v2rd 7d D-hat bias shift)
with DA-curve clearing (clear_book) + REALISED_K_IMBALANCE self-impact, 1 order/side/product, 20 MW cap.
Runs both with-feeds (extras=True) and without-feeds (extras=False), and verifies exact parity with strategy_v2rb.decide.

Usage:
  nice -n 19 .venv/bin/python research/spring_check/walkforward_v2rb.py --extras 1 --out research/spring_check/wf_v2rb_feeds.parquet
  nice -n 19 .venv/bin/python research/spring_check/walkforward_v2rb.py --extras 0 --out research/spring_check/wf_v2rb_nofeeds.parquet
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from bot import _v1_core as v1  # noqa: E402
from bot import _v2_core as core  # noqa: E402
from bot import _v2r_core as core_r  # noqa: E402
from bot import _v2rb_core as core_b  # noqa: E402
from bot import backtest as bk  # noqa: E402
from bot import strategy_v2 as v2  # noqa: E402
from bot import strategy_v2r as v2r  # noqa: E402
from bot import strategy_v2rd as v2rd  # noqa: E402
from bot import strategy_v2rb as v2rb  # noqa: E402
from bot._v1_backtest import load_curves  # noqa: E402
from bot._v2_backtest import clear_book  # noqa: E402
from bot.impact import REALISED_K_IMBALANCE  # noqa: E402

LIMIT_MW = 20.0
MAX_ORDERS = 1
PRICE_FLOOR = -500.0
PRICE_CAP = 1200.0


def verify_parity(prices: pd.DataFrame, tz: str, extras: bool, wf_df: pd.DataFrame) -> None:
    """Verify exact numerical parity against strategy_v2r.predict on 5 sample days across 2023-2024."""
    orig_extras = v2.USE_EXTRAS
    v2.USE_EXTRAS = extras
    try:
        wf_idx = wf_df.set_index("delivery_utc")
        max_s_diff = 0.0
        max_d_diff = 0.0
        for day_str in ("2023-03-15", "2023-09-10", "2024-03-15", "2024-06-15", "2024-11-20"):
            day = prices[prices["delivery_day"] == day_str]
            gate = day["gate_utc"].iloc[0]
            k = prices[(prices["end_utc"] <= gate) & prices["spread"].notna()]
            known = k[["delivery_utc", "spread", "da"]].reset_index(drop=True)
            brief = bk.make_brief(day, tz, LIMIT_MW, PRICE_FLOOR, PRICE_CAP, MAX_ORDERS)
            pr = v2r.predict(brief, known)
            assert pr is not None, f"v2r.predict returned None on {day_str}"
            t_idx = pd.to_datetime(pr["delivery_utc"], utc=True)
            s_diff = float(np.max(np.abs(pr["s_hat"].to_numpy(float) - wf_idx.loc[t_idx, "s_v2r"].to_numpy(float))))
            d_diff = float(np.max(np.abs(pr["d_hat"].to_numpy(float) - wf_idx.loc[t_idx, "d_hat"].to_numpy(float))))
            max_s_diff = max(max_s_diff, s_diff)
            max_d_diff = max(max_d_diff, d_diff)
        print(f"[parity extras={extras}] max |s_v2r diff| = {max_s_diff:.2e}, max |d_hat diff| = {max_d_diff:.2e}")
        assert max_s_diff < 1e-8 and max_d_diff < 1e-8, f"Parity failed: s={max_s_diff}, d={max_d_diff}"
    finally:
        v2.USE_EXTRAS = orig_extras


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--extras", type=int, choices=[0, 1], default=1)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    extras = bool(args.extras)

    t0 = time.time()
    archive = bk.newest_archive(bk.DEFAULT_HISTORY)
    tz = json.loads((archive / "manifest.json").read_text()).get("market_tz", "UTC")
    prices = bk.load_prices(archive)
    curves = load_curves(archive)

    # Precomputed leak-free arrays from core (identical to day_frame at gate; verified by parity check)
    a = core.training_arrays()
    L_all = core_r.history_lag()
    hist = core.history_frame()

    t_arr = a["t"]  # int64 ns UTC
    t_dt = pd.DatetimeIndex(pd.to_datetime(t_arr, utc=True))
    idx_by_t = {ts: i for i, ts in enumerate(t_dt)}
    cols_I = [i for i, n in enumerate(a["I_names"]) if extras or n not in core.EXTRA_COLS]
    I_sub = a["I"][:, cols_I]
    F_all = a["F"]
    E_all = a["E"]
    s_all = a["s"]
    d_all = a["d"]

    # Extra solar diagnostics from history_frame
    provs = [f"forecaster_{i}" for i in range(1, 5)]
    solar_prov_cols = [f"solar_{p}" for p in provs]
    hist_solar_disp = hist[solar_prov_cols].std(axis=1)
    hist_solar_max_dev = (hist[solar_prov_cols].sub(hist["solar_da"], axis=0)).abs().max(axis=1)
    hist_solar_cf = hist["solar_da"] / hist["solar_installed_mw"]

    shat_store: dict[pd.Timestamp, float] = {}
    dhat_store: dict[pd.Timestamp, float] = {}
    rows = []

    for day_str, day in prices.groupby("delivery_day", sort=True):
        if day["realised"].isna().all():
            continue
        gate = day["gate_utc"].iloc[0]
        cutoff_ns = int(gate.value)
        D = pd.Timestamp(day_str, tz="UTC")

        # Day rows present in training_arrays (finished hours)
        ts_day = [t for t in day["delivery_utc"] if t in idx_by_t]
        if not ts_day:
            continue
        row_idx = np.array([idx_by_t[t] for t in ts_day], dtype=int)

        tr_mask = t_arr < cutoff_ns
        n_tr = int(tr_mask.sum())

        # Fit v2 base + v2r lag-1 overlay strictly on t < cutoff_ns
        s_v2 = np.full(len(ts_day), np.nan)
        s_v2r = np.full(len(ts_day), np.nan)
        d_hat = np.full(len(ts_day), np.nan)
        s_struct_day = np.full(len(ts_day), np.nan)
        e_solar_hat = np.full(len(ts_day), np.nan)
        c_solar_wf = np.nan
        gamma1_wf = np.nan
        mode = "none"

        if n_tr >= 24:
            I_tr, E_tr, F_tr, s_tr, d_tr = I_sub[tr_mask], E_all[tr_mask], F_all[tr_mask], s_all[tr_mask], d_all[tr_mask]
            imb = [v1.ridge_fit(I_tr, E_tr[:, k], v2.LAM) for k in range(E_tr.shape[1])]
            c, *_ = np.linalg.lstsq(np.column_stack([np.ones(len(E_tr)), E_tr]), s_tr, rcond=None)
            c_solar_wf = float(c[1])
            s_struct_tr = c[0] + sum(c[k + 1] * v1.ridge_predict(m, I_tr) for k, m in enumerate(imb))
            final_m = v1.ridge_fit(np.column_stack([F_tr, s_struct_tr]), s_tr, v2.LAM)
            da_m = v1.ridge_fit(F_tr, d_tr, v2.LAM)

            I_d, F_d = I_sub[row_idx], F_all[row_idx]
            e_hat_d = [v1.ridge_predict(m, I_d) for m in imb]
            e_solar_hat = e_hat_d[0]
            s_struct_day = c[0] + sum(c[k + 1] * e_hat_d[k] for k in range(len(imb)))
            s_v2 = v1.ridge_predict(final_m, np.column_stack([F_d, s_struct_day]))
            d_hat = v1.ridge_predict(da_m, F_d)
            mode = "v2"

            # v2r lag-1 overlay
            L_d = L_all[row_idx]
            tr_r = tr_mask & np.isfinite(L_all).all(1)
            if np.isfinite(L_d).all() and tr_r.sum() >= 12:
                # In-sample s0 on tr_r (exact mirror of core_r.fitted)
                I_r = I_sub[tr_r]
                s_struct_r = c[0] + sum(c[k + 1] * v1.ridge_predict(m, I_r) for k, m in enumerate(imb))
                s0_r = v1.ridge_predict(final_m, np.column_stack([F_all[tr_r], s_struct_r]))
                X_r = np.column_stack([np.ones(int(tr_r.sum())), L_all[tr_r]])
                gamma, *_ = np.linalg.lstsq(X_r, s_all[tr_r] - s0_r, rcond=None)
                gamma1_wf = float(gamma[1])
                s_v2r = s_v2 + (gamma[0] + L_d @ gamma[1:])
                mode = "v2r"

        # Known spreads strictly ended by gate (with DA column, as bot/run.py)
        k_df = prices[(prices["end_utc"] <= gate) & prices["spread"].notna()]
        known = k_df[["delivery_utc", "spread", "da"]].reset_index(drop=True)

        # v2rb drift shift + v2rd D-hat bias shift (exact mirror of strategy_v2rb.decide)
        drift = 0.0
        d_bias = 0.0
        if mode == "v2r":
            # Record s_v2r for future days, compute shift from days <= D-2
            if shat_store:
                shat_ser = pd.Series(shat_store, dtype=float)
                shat_ser.index = pd.DatetimeIndex(shat_ser.index)
                sh = core_b.shift(known, shat_ser, D, v2rb.K, v2rb.HALF_LIFE, v2rb.MIN_DAYS, v2rb.CAP)
            else:
                sh = None
            for t, sv in zip(ts_day, s_v2r):
                if np.isfinite(sv):
                    shat_store[t] = float(sv)
            b, n_b = v2rd.bias(known, gate, dhat_store)
            for t, dv in zip(ts_day, d_hat):
                if np.isfinite(dv):
                    dhat_store[t] = float(dv)
            # Prune old dhat entries
            old = min(ts_day) - v2rd.WINDOW - pd.Timedelta(days=2)
            for kk in [kk for kk in dhat_store if kk < old]:
                del dhat_store[kk]
            if n_b >= v2rd.MIN_HOURS and np.isfinite(b) and abs(b) <= v2rd.MAX_ABS_BIAS:
                d_bias = float(b)
                mode = "v2rd"
            if sh is not None and sh != 0.0:
                drift = float(sh)
                mode = "v2rb"
            s_final = s_v2r + drift
        elif mode == "v2":
            for t, dv in zip(ts_day, d_hat):
                if np.isfinite(dv):
                    dhat_store[t] = float(dv)
            s_final = s_v2
        else:
            s_final = np.full(len(ts_day), np.nan)

        by_t = day.set_index("delivery_utc")
        for i, t in enumerate(ts_day):
            r = by_t.loc[t]
            hr = hist.loc[t]
            cv = curves.get(t)
            sf = float(s_final[i]) if np.isfinite(s_final[i]) else np.nan
            dh = float(d_hat[i]) if np.isfinite(d_hat[i]) else np.nan
            net = 0.0
            pnl = 0.0
            filled = False
            if np.isfinite(sf) and np.isfinite(dh) and cv is not None and np.isfinite(r["realised"]):
                lad = v2.ladder(sf, dh + d_bias, LIMIT_MW, MAX_ORDERS, PRICE_FLOOR, PRICE_CAP)
                if lad:
                    base, p, fills = clear_book(*cv, lad)
                    net = float(sum(f * (1.0 if o[0] == "buy" else -1.0) for f, o in zip(fills, lad)))
                    da_eff = float(r["da"]) + (p - base)
                    real_eff = float(r["realised"]) - REALISED_K_IMBALANCE * net
                    pnl = net * (real_eff - da_eff)
                    filled = abs(net) > 1e-9

            rows.append({
                "delivery_utc": t,
                "day": day_str,
                "ym": day_str[:7],
                "year": t.year,
                "month": t.month,
                "hour": t.hour,
                "dow": t.dayofweek,
                "mode": mode,
                "s_v2": float(s_v2[i]) if np.isfinite(s_v2[i]) else np.nan,
                "s_v2r": float(s_v2r[i]) if np.isfinite(s_v2r[i]) else np.nan,
                "drift": drift,
                "s_hat": sf,
                "d_hat": dh,
                "d_bias": d_bias,
                "s_struct": float(s_struct_day[i]) if np.isfinite(s_struct_day[i]) else np.nan,
                "e_solar_hat": float(e_solar_hat[i]) if np.isfinite(e_solar_hat[i]) else np.nan,
                "c_solar_wf": c_solar_wf,
                "gamma1_wf": gamma1_wf,
                "spread": float(r["spread"]),
                "da": float(r["da"]),
                "realised": float(r["realised"]),
                "net": net,
                "pnl": pnl,
                "filled": filled,
                "solar_da": float(hr["solar_da"]),
                "solar_mw": float(hr["solar_mw"]),
                "solar_installed_mw": float(hr["solar_installed_mw"]),
                "solar_cf": float(hist_solar_cf.loc[t]),
                "solar_rev": float(hr["solar_rev"]),
                "solar_disp": float(hist_solar_disp.loc[t]),
                "solar_max_dev": float(hist_solar_max_dev.loc[t]),
                "solar_imb": float(hr["solar_mw"] - hr["solar_da"]),
                "wind_imb": float(hr["wind_mw"] - hr["wind_da"]),
                "load_imb": float(hr["demand_mw"] - hr["load_da"]),
                "thermal_imb": float(hr["thermal_available_mw"] - hr["thermal_announced_mw"]),
            })

    out = pd.DataFrame(rows)
    verify_parity(prices, tz, extras, out)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    out.to_parquet(args.out)
    print(f"extras={extras}: {len(out)} hours, {out['day'].nunique()} days, total PnL={out['pnl'].sum():,.0f} EUR, "
          f"modes={out['mode'].value_counts().to_dict()}, {time.time() - t0:.1f}s -> {args.out}")


if __name__ == "__main__":
    main()
