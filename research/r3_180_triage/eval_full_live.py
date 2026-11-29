"""Full-live-dataset (all ~778 days: 2025 + 2026 R2 + R3 180 MW) evaluation of tiny single-lever changes vs current bot/strategy.py.

Read-only on data/market_index/live.sqlite3 (?mode=ro). Never mutates live state or caches.
Strictly gate-causal (delivery_end <= gate_utc).
Impact-aware scoring across K_self in {0.0087, 0.02, 0.028} EUR/MWh/MW.
"""
from __future__ import annotations

import json
import sqlite3
import urllib.request
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from bot import strategy, strategy_v2, strategy_v2rb, strategy_v2rd, strategy_v2rs

if hasattr(strategy_v2rd, "_save_dhat"):
    strategy_v2rd._save_dhat = lambda *a, **k: None
if hasattr(strategy_v2rb, "_save"):
    strategy_v2rb._save = lambda *a, **k: None

CACHE_PATH = Path("research/r3_180_triage/full_live_signals.parquet")


def fetch_r3_anchor() -> pd.DataFrame:
    with urllib.request.urlopen("http://10.77.42.1/dashboard/api/agent/v1/rounds/r3/analysis", timeout=30) as r:
        ana = json.loads(r.read().decode())
    rows = []
    for row in ana["rows"]:
        if not row.get("realised_available"):
            continue
        rows.append({
            "delivery_utc": pd.Timestamp(row["delivery_utc"]),
            "actual_mw": (row.get("team") or {}).get("net_energy_mwh"),
        })
    return pd.DataFrame(rows).drop_duplicates(subset=["delivery_utc"], keep="last")


def build_full_signals() -> pd.DataFrame:
    con = sqlite3.connect("file:data/market_index/live.sqlite3?mode=ro", uri=True)
    q = """
    SELECT h.delivery_utc, h.delivery_end, h.day_ahead_price_eur_mwh AS da,
           h.realised_price_eur_mwh AS rt, h.spread_eur_mwh AS spread
    FROM hourly h JOIN releases r ON h.release_id = r.id
    WHERE r.voided_by IS NULL AND h.realised_available = 1
    ORDER BY r.first_seen_utc ASC
    """
    hdf = pd.read_sql_query(q, con).drop_duplicates(subset=["delivery_utc"], keep="last").copy()
    hdf["delivery_utc"] = pd.to_datetime(hdf["delivery_utc"], utc=True)
    hdf["delivery_end"] = pd.to_datetime(hdf["delivery_end"], utc=True)

    brows = con.execute(
        "SELECT delivery_day, gate_utc, payload_json FROM briefs ORDER BY delivery_day, first_seen_utc"
    ).fetchall()
    con.close()

    briefs: dict[str, dict[str, Any]] = {}
    for day, gate_utc, pj in brows:
        b = json.loads(pj)
        b["gate_utc"] = gate_utc
        briefs[day] = b

    strategy_v2rd._DHAT.clear()
    if hasattr(strategy_v2rb, "core_b") and hasattr(strategy_v2rb.core_b, "_SHAT"):
        strategy_v2rb.core_b._SHAT.clear()

    orig_ladder = strategy_v2rs.ladder
    rows = []
    days_sorted = sorted(briefs.keys())
    print(f"Extracting causal signals from {len(days_sorted)} briefs ({days_sorted[0]}..{days_sorted[-1]})...", flush=True)

    for idx_d, day in enumerate(days_sorted):
        brief = briefs[day]
        gate = pd.Timestamp(brief["gate_utc"])
        if gate.tzinfo is None:
            gate = gate.tz_localize("UTC")
        sp_avail = hdf[hdf["delivery_end"] <= gate][["delivery_utc", "delivery_end", "da", "spread"]].copy()

        calls: list[tuple[float, float, float, int, float, float]] = []

        def cap_ladder(s_hat, d_hat, cap_mw, n, lo, hi):
            calls.append((float(s_hat), float(d_hat), float(cap_mw), int(n), float(lo), float(hi)))
            return strategy.beta_ladder(s_hat, d_hat, cap_mw, n, lo, hi, orig_ladder)

        strategy_v2rs.ladder = cap_ladder
        try:
            _ = strategy_v2rs.decide(brief, sp_avail, thermal=True)
        finally:
            strategy_v2rs.ladder = orig_ladder

        prods = [pd.Timestamp(p) for p in brief.get("products", [])]
        for i, p in enumerate(prods):
            if i < len(calls):
                sh, dh, cap, n_ord, lo, hi = calls[i]
                rows.append({
                    "delivery_utc": p,
                    "day": day,
                    "gate_utc": gate,
                    "hr": p.hour,
                    "wd": p.day_of_week,
                    "s_hat": sh,
                    "d_hat": dh,
                    "cap_mw": cap,
                    "n_ord": n_ord,
                    "lo": lo,
                    "hi": hi,
                })
        if (idx_d + 1) % 200 == 0:
            print(f"  processed {idx_d + 1}/{len(days_sorted)} briefs...", flush=True)

    df = pd.DataFrame(rows)
    df = df.merge(hdf[["delivery_utc", "delivery_end", "da", "rt", "spread"]], on="delivery_utc", how="inner")
    df = df.sort_values("delivery_utc").reset_index(drop=True)
    return df


def add_causal_hour_bias(df: pd.DataFrame, window_days: int = 14, ewma_hl: float | None = None) -> pd.Series:
    """Strictly gate-causal per-UTC-hour trailing mean (or EWMA) of (spread - s_hat) using delivery_end <= gate_utc."""
    err = (df["spread"] - df["s_hat"]).to_numpy(dtype=float)
    del_end = df["delivery_end"]
    hrs = df["hr"].to_numpy()
    out = np.zeros(len(df), dtype=float)
    win = pd.Timedelta(days=window_days)
    for day, idx in df.groupby("day").groups.items():
        gate = df.loc[idx[0], "gate_utc"]
        mask_time = ((del_end <= gate) & (del_end > gate - win)).to_numpy()
        for i in idx:
            m = mask_time & (hrs == hrs[i])
            if int(m.sum()) >= 5:
                vals = err[m]
                if ewma_hl is not None:
                    ages = (gate - del_end[m]).dt.total_seconds().to_numpy() / 86400.0
                    w = np.exp(-np.log(2.0) * ages / ewma_hl)
                    out[i] = float(np.sum(w * vals) / np.sum(w))
                else:
                    out[i] = float(np.mean(vals))
    return pd.Series(out, index=df.index)


def simulate_fills(
    df: pd.DataFrame,
    s_eff: np.ndarray,
    *,
    beta: float = 0.05,
    night_off: bool = True,
    deadzone: float = 0.0,
    soft_dz: bool = False,
) -> np.ndarray:
    rs = strategy_v2rs
    k_real = strategy_v2.K_REAL
    fills = np.zeros(len(df), dtype=float)
    hrs = df["hr"].to_numpy()
    wds = df["wd"].to_numpy()
    dhats = df["d_hat"].to_numpy()
    das = df["da"].to_numpy()
    caps = df["cap_mw"].to_numpy()
    ns = df["n_ord"].to_numpy()
    los = df["lo"].to_numpy()
    his = df["hi"].to_numpy()

    for i in range(len(df)):
        h = int(hrs[i])
        if night_off and h < 6:
            continue
        s = float(s_eff[i])
        if not np.isfinite(s) or s == 0.0:
            continue
        abss = abs(s)
        if abss < deadzone:
            continue
        s_size = (abss - deadzone) if soft_dz else abss
        q = min(float(caps[i]), beta * s_size / (2.0 * k_real))
        if q <= 0.0:
            continue

        n = int(ns[i])
        na = min(n, max(1, round(n * rs.FRAC)))
        if wds[i] == 5 and s > 0 and abss < rs.WEAK_S:
            off = 0.0
        else:
            off = rs.WEAK_OFF if abss < rs.WEAK_S else rs.OFF
        tranches = rs._tranches(s, float(dhats[i]), q * rs.FRAC, na, float(los[i]), float(his[i]), off)
        if na < n and rs.FRAC < 1:
            tranches += rs._tranches(s, float(dhats[i]), q * (1.0 - rs.FRAC), n - na, float(los[i]), float(his[i]), 0.0)
        da = float(das[i])
        f_mw = 0.0
        for side, price, vol in tranches:
            if side == "buy" and price >= da:
                f_mw += vol
            elif side == "sell" and price <= da:
                f_mw -= vol
        fills[i] = f_mw
    return fills


def score_arm(
    df: pd.DataFrame,
    q_cand: np.ndarray,
    q_base: np.ndarray,
    q_anchor: np.ndarray,
    k_vals: tuple[float, ...] = (0.0087, 0.02, 0.028),
) -> dict[str, Any]:
    sp = df["spread"].to_numpy()
    days = df["day"].to_numpy()
    months = pd.Series(days).str.slice(0, 7).to_numpy()
    res: dict[str, Any] = {"avg_absmw": float(np.mean(np.abs(q_cand[df["hr"].to_numpy() >= 6])))}
    for k in k_vals:
        pnl_c = q_cand * (sp - k * (q_cand - q_anchor))
        pnl_b = q_base * (sp - k * (q_base - q_anchor))
        s_c = pd.Series(pnl_c).groupby(days).sum()
        s_b = pd.Series(pnl_b).groupby(days).sum()
        d = s_c - s_b
        dm = pd.Series(pnl_c - pnl_b).groupby(months).sum()
        n = len(d)
        mean_c = float(s_c.mean())
        mean_d = float(d.mean())
        sd_d = float(d.std(ddof=1)) if n > 1 else 0.0
        t = mean_d / (sd_d / np.sqrt(n)) if sd_d > 0 else 0.0
        ex5 = float(d.sort_values().iloc[:-5].sum()) if n > 5 else float(d.sum())
        half = n // 2
        h1 = float(d.iloc[:half].mean())
        h2 = float(d.iloc[half:].mean())
        sharpe = float(s_c.mean() / s_c.std(ddof=1) * np.sqrt(252)) if s_c.std(ddof=1) > 0 else 0.0
        cum = s_c.cumsum()
        maxdd = float((cum - cum.cummax()).min())
        res[k] = {
            "tot": float(s_c.sum()),
            "mean": mean_c,
            "delta": mean_d,
            "t": t,
            "ex5": ex5,
            "h1": h1,
            "h2": h2,
            "sharpe": sharpe,
            "maxdd": maxdd,
            "m_pos": int((dm > 0).sum()),
            "m_neg": int((dm < 0).sum()),
            "worst_day": float(s_c.min()),
        }
    return res


def main() -> None:
    df = build_full_signals()
    r3_anc = fetch_r3_anchor()
    df = df.merge(r3_anc, on="delivery_utc", how="left")

    print("Computing strictly gate-causal per-UTC-hour residual biases...", flush=True)
    df["hb14"] = add_causal_hour_bias(df, window_days=14)
    df["hb21"] = add_causal_hour_bias(df, window_days=21)
    df["hb30"] = add_causal_hour_bias(df, window_days=30)
    df["hbew10"] = add_causal_hour_bias(df, window_days=30, ewma_hl=10.0)
    df.to_parquet(CACHE_PATH, index=False)

    # Precompute base fills on entire dataset
    s0 = df["s_hat"].to_numpy()
    q_base_all = simulate_fills(df, s0, beta=0.05)

    # Precompute all tiny single-lever candidate fills once across all 778 days
    arm_specs: list[tuple[str, np.ndarray]] = [
        ("BASE current (strategy.py b=0.05)", q_base_all),
        ("hb14 k=0.35 (b=0.05)", simulate_fills(df, s0 + 0.35 * df["hb14"].to_numpy(), beta=0.05)),
        ("hb14 k=0.50 (b=0.05)", simulate_fills(df, s0 + 0.50 * df["hb14"].to_numpy(), beta=0.05)),
        ("hb14 k=0.70 (b=0.05)", simulate_fills(df, s0 + 0.70 * df["hb14"].to_numpy(), beta=0.05)),
        ("hb21 k=0.35 (b=0.05)", simulate_fills(df, s0 + 0.35 * df["hb21"].to_numpy(), beta=0.05)),
        ("hb21 k=0.50 (b=0.05)", simulate_fills(df, s0 + 0.50 * df["hb21"].to_numpy(), beta=0.05)),
        ("hb21 k=0.70 (b=0.05)", simulate_fills(df, s0 + 0.70 * df["hb21"].to_numpy(), beta=0.05)),
        ("hb30 k=0.50 (b=0.05)", simulate_fills(df, s0 + 0.50 * df["hb30"].to_numpy(), beta=0.05)),
        ("hbew10 k=0.50 (b=0.05)", simulate_fills(df, s0 + 0.50 * df["hbew10"].to_numpy(), beta=0.05)),
        ("hbew10 k=0.70 (b=0.05)", simulate_fills(df, s0 + 0.70 * df["hbew10"].to_numpy(), beta=0.05)),
        ("dz20 (b=0.05)", simulate_fills(df, s0, beta=0.05, deadzone=20.0)),
        ("soft_dz15 (b=0.10)", simulate_fills(df, s0, beta=0.10, deadzone=15.0, soft_dz=True)),
        ("hb14 k=0.50 (b=0.075)", simulate_fills(df, s0 + 0.50 * df["hb14"].to_numpy(), beta=0.075)),
        ("hb21 k=0.50 (b=0.075)", simulate_fills(df, s0 + 0.50 * df["hb21"].to_numpy(), beta=0.075)),
        ("hb14 k=0.50 + dz15 (b=0.05)", simulate_fills(df, s0 + 0.50 * df["hb14"].to_numpy(), beta=0.05, deadzone=15.0)),
        ("hb21 k=0.50 + soft_dz15 (b=0.10)", simulate_fills(df, s0 + 0.50 * df["hb21"].to_numpy(), beta=0.10, deadzone=15.0, soft_dz=True)),
    ]

    # Anchor: use actual_mw where available (R3), else q_base_all
    q_anchor_all = np.where(df["actual_mw"].notna(), df["actual_mw"].fillna(0.0).to_numpy(), q_base_all)

    slices = [
        ("ALL LIVE (2025-01-01 .. latest)", np.ones(len(df), dtype=bool)),
        ("2025 LIVE (R1 20MW + R2-2025 60MW)", df["day"].to_numpy() < "2026-01-01"),
        ("2026 R2 (60MW: 2026-01-01..11-22)", (df["day"].to_numpy() >= "2026-01-01") & (df["day"].to_numpy() < "2026-11-23")),
        ("R3 180MW (2026-11-23 .. latest)", df["day"].to_numpy() >= "2026-11-23"),
    ]

    for title, mask in slices:
        sub = df[mask].reset_index(drop=True)
        qb = q_base_all[mask]
        qa = q_anchor_all[mask]
        print(f"\n{'='*140}")
        print(f"  {title} | {sub['day'].nunique()} days ({sub['day'].min()}..{sub['day'].max()}) | K_self=0.020 (companion 0.0087 / 0.028)")
        print(f"{'='*140}")
        hdr = f"{'Arm':34s} | {'|MW|':>4s} | {'Tot(k)':>7s} {'€/day':>6s} | {'Δ€/d':>6s} {'t':>5s} {'ex5(k)':>7s} {'H1Δ':>6s} {'H2Δ':>6s} {'m+/m-':>5s} | {'Shrp':>5s} {'MaxDD':>7s} | {'K0087':>6s} {'K028':>6s}"
        print(hdr)
        print("-" * len(hdr))
        for name, qc_all in arm_specs:
            sc = score_arm(sub, qc_all[mask], qb, qa)
            m = sc[0.02]
            ml = sc[0.0087]
            mh = sc[0.028]
            print(
                f"{name:34s} | {sc['avg_absmw']:4.1f} | {m['tot']/1e3:+7.1f} {m['mean']:+6.0f} | "
                f"{m['delta']:+6.0f} {m['t']:+5.2f} {m['ex5']/1e3:+7.1f} {m['h1']:+6.0f} {m['h2']:+6.0f} "
                f"{m['m_pos']:2d}/{m['m_neg']:<2d} | {m['sharpe']:+5.2f} {m['maxdd']/1e3:+7.1f} | {ml['delta']:+6.0f} {mh['delta']:+6.0f}"
            )


if __name__ == "__main__":
    main()
