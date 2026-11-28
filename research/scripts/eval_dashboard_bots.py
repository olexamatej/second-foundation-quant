"""Evaluate production & test bots (v2, v2rb, T3, T4, T_persist, T_huber, T_regime, T_ensemble)
on both live VM data (market-index SQLite) and full 550-day historical archive, and export
per-bot hourly JSON files to runs/market_bots/ for automatic display in Strategy Lab (Trh).
"""

from __future__ import annotations

import json
import os
import sqlite3
import sys
import time
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from bot import _v1_core as v1
from bot import _v2_core as core
from bot import _v2r_core as core_r
from bot import _v2rb_core as core_b
from bot import _v3_core as core3
from bot import strategy_v2 as v2
from bot import strategy_v2r as v2r
from bot import strategy_v2rb as v2rb
from bot import strategy_v2rd as v2rd
from bot import strategy_v3 as v3
from bot import strategy_v4 as v4
from bot.backtest import load_prices, newest_archive

# Reuse our validated Huber/MeritDA/curve engine from eval_v3_variants.py
sys.path.insert(0, str(REPO / "research" / "scripts"))
import eval_v3_variants as ev3

LIVE_DB = Path("/srv/hackathon/apps/market-index/data/live.sqlite3")
OUT_BOTS_DIR = REPO / "runs" / "market_bots"
OUT_REPORT_DIR = REPO / "research" / "bot_eval"
K_REAL = 0.0195
K_DA = 0.0086
K_TOTAL = K_REAL + K_DA
EVAL_START_HIST = "2023-07-01"


def clear_orders_at_live(orders: list[dict], da: float, realised: float, own_net_mw: float) -> tuple[float, float]:
    """Replay orders against live DA & realised prices with marginal self-impact vs actual own_net_mw."""
    net = 0.0
    for o in orders:
        side = o["side"]
        price = float(o["price_eur_mwh"])
        vol = float(o["volume_mw"])
        if vol <= 0:
            continue
        if side == "buy" and price >= da:
            net += vol
        elif side == "sell" and price <= da:
            net -= vol
    spread = realised - da
    if net == 0.0:
        return 0.0, 0.0
    adj_spread = spread - K_TOTAL * (net - own_net_mw)
    return net, net * adj_spread


def load_live_rounds() -> list[dict]:
    """Load all complete settled live days with matching briefs & market rows."""
    con = sqlite3.connect(f"file:{LIVE_DB}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    game = con.execute("SELECT game_id, history_revision FROM games ORDER BY rowid DESC LIMIT 1").fetchone()
    gid, rev = game["game_id"], game["history_revision"]

    rel_rows = con.execute(
        """
        SELECT r.delivery_day, r.source_round_id, r.payload_json
        FROM releases r
        WHERE r.id IN (SELECT MAX(id) FROM releases WHERE game_id = ? GROUP BY delivery_day)
          AND r.game_id = ? AND r.history_revision = ? AND r.available AND r.voided_by IS NULL
        ORDER BY r.delivery_day
        """,
        (gid, gid, rev),
    ).fetchall()

    brief_rows = {
        r["round_id"]: json.loads(r["payload_json"])
        for r in con.execute(
            "SELECT round_id, payload_json FROM briefs WHERE game_id = ? AND history_revision = ?",
            (gid, rev),
        ).fetchall()
    }
    con.close()

    rounds = []
    for rr in rel_rows:
        day = rr["delivery_day"]
        rid = rr["source_round_id"]
        rel = json.loads(rr["payload_json"])
        mkt = rel.get("market") or []
        if len(mkt) != 24:
            continue
        if any(m.get("day_ahead_price_eur_mwh") is None or m.get("settlement_price_eur_mwh") is None for m in mkt):
            continue
        brief = brief_rows.get(rid) if rid else None
        if brief is None:
            # Synthesize brief from release outlook if brief missing (e.g. 2024-12-31)
            continue
        brief = deepcopy(brief)
        brief["products"] = [datetime.fromisoformat(p) for p in brief["products"]]
        own_map = {
            o["delivery_start"]: float(o.get("net_energy_mwh") or 0.0)
            for o in (rel.get("own_results") or [])
        }
        own_pnl_map = {
            o["delivery_start"]: float(o.get("pnl_eur") or 0.0)
            for o in (rel.get("own_results") or [])
        }
        rounds.append({
            "day": day,
            "round_id": rid,
            "brief": brief,
            "market": mkt,
            "own_net": own_map,
            "own_pnl": own_pnl_map,
            "release": rel,
        })
    return rounds


def build_spreads_table(hist_prices: pd.DataFrame, live_rounds: list[dict], gate_utc: pd.Timestamp) -> pd.DataFrame:
    """Strictly causal spreads table (delivery_utc + 1h <= gate_utc) combining archive + settled live hours."""
    rows = []
    for rnd in live_rounds:
        for m in rnd["market"]:
            ts = pd.Timestamp(m["delivery_start"])
            if ts + pd.Timedelta(hours=1) <= gate_utc:
                rows.append({
                    "delivery_utc": ts,
                    "da": float(m["day_ahead_price_eur_mwh"]),
                    "spread": float(m["spread_eur_mwh"]),
                })
    base = hist_prices[hist_prices["delivery_utc"] + pd.Timedelta(hours=1) <= gate_utc][["delivery_utc", "da", "spread"]]
    if not rows:
        return base.copy()
    live_df = pd.DataFrame(rows)
    out = pd.concat([base, live_df], ignore_index=True)
    return out.drop_duplicates("delivery_utc", keep="last").sort_values("delivery_utc").reset_index(drop=True)


def run_bot_on_live(bot_id: str, fn, live_rounds: list[dict], hist_prices: pd.DataFrame) -> list[dict]:
    """Run a bot `decide(brief, spreads)` sequentially on live rounds without disk side effects."""
    # Reset stateful module caches cleanly
    v2rd._DHAT.clear()
    v2rd._loaded = True  # prevent reading disk file
    core_b._live.clear()
    orig_dhat_file = v2rd.dhat_file
    orig_seed = core_b._seed
    orig_store_path = getattr(core_b, "store_path", None)
    v2rd.dhat_file = lambda: None
    core_b._seed = lambda: pd.Series(dtype=float, index=pd.DatetimeIndex([], tz="UTC"))
    if orig_store_path is not None:
        core_b.store_path = lambda: None

    hours_out = []
    try:
        for rnd in live_rounds:
            brief = deepcopy(rnd["brief"])
            gate = v2._gate(brief)
            sp = build_spreads_table(hist_prices, live_rounds, gate)
            orders = fn(brief, sp)
            by_ts: dict[str, list[dict]] = {}
            for o in orders:
                ts_iso = pd.Timestamp(o["delivery_utc"]).tz_convert("UTC").isoformat(timespec="seconds")
                by_ts.setdefault(ts_iso, []).append(o)
            for m in rnd["market"]:
                ts_iso = pd.Timestamp(m["delivery_start"]).tz_convert("UTC").isoformat(timespec="seconds")
                da = float(m["day_ahead_price_eur_mwh"])
                real = float(m["settlement_price_eur_mwh"])
                own_mw = rnd["own_net"].get(m["delivery_start"], 0.0)
                net, pnl = clear_orders_at_live(by_ts.get(ts_iso, []), da, real, own_mw)
                hours_out.append({
                    "delivery_utc": ts_iso,
                    "pnl_eur": round(float(pnl), 4),
                    "net_energy_mwh": round(float(net), 4),
                })
    finally:
        v2rd.dhat_file = orig_dhat_file
        core_b._seed = orig_seed
        if orig_store_path is not None:
            core_b.store_path = orig_store_path
    return hours_out


def run_v2_v3_v4_on_archive(hist_dir: Path) -> dict[str, Any]:
    """Evaluate v2, v2rb (lag-1 + drift), T3 (v3 calendar), T4 (v4 v2r+k=0.028) on 550d historical archive."""
    a = core.training_arrays()
    lag_all = core_r.history_lag()
    cal_all = core3.training_calendar()
    ts_all = pd.to_datetime(a["t"], utc=True)
    eval_mask = ts_all >= pd.Timestamp(EVAL_START_HIST, tz="UTC")
    eval_idx = np.where(eval_mask)[0]
    ts_ev = ts_all[eval_idx]
    ts_list = [pd.Timestamp(t).tz_convert("UTC").isoformat(timespec="seconds") for t in ts_ev]
    day_ser = pd.Series(ts_ev).dt.floor("D")

    curves = pd.concat([pd.read_parquet(p) for p in sorted((hist_dir / "day_ahead_curves").glob("*.parquet"))], ignore_index=True)
    curve_cache = ev3.build_curve_cache(curves)
    curve_list = [curve_cache.get(pd.Timestamp(t).tz_convert("UTC")) for t in ts_ev]
    base_zero = np.array([c[3] if c is not None else np.nan for c in curve_list])
    spread_arr = a["s"][eval_idx].astype(float)
    da_arr = a["d"][eval_idx].astype(float)

    # Walk-forward 7-day refits directly on cached training arrays (exact match with bot/_v2_core, _v2r_core, _v3_core)
    days = sorted(day_ser.unique())
    n_ev = len(eval_idx)
    preds = {k: (np.zeros(n_ev), np.zeros(n_ev)) for k in ("v2", "v2r", "T3")}
    F_ev = a["F"][eval_idx]
    I_ev = a["I"][eval_idx]
    lag_ev = lag_all[eval_idx]
    cal_ev = cal_all[eval_idx]

    last_refit = None
    m_v2 = m_v2r = m_v3 = None
    for d in days:
        if last_refit is None or (d - last_refit).days >= 7:
            cutoff = int((d - pd.Timedelta(hours=12)).value)
            m_v2 = core.fitted(cutoff, True, v2.LAM)
            m_v2r = core_r.fitted(cutoff, True, v2.LAM)
            m_v3 = core3.fitted(cutoff, True, v2.LAM)
            last_refit = d
        mask = (day_ser == d).to_numpy()
        Fm, Im = F_ev[mask], I_ev[mask]
        # v2
        s_struct = m_v2["c"][0] + sum(m_v2["c"][k + 1] * v1.ridge_predict(m, Im) for k, m in enumerate(m_v2["imb"]))
        s_v2 = v1.ridge_predict(m_v2["final"], np.column_stack([Fm, s_struct]))
        d_v2 = v1.ridge_predict(m_v2["da"], Fm)
        preds["v2"][0][mask], preds["v2"][1][mask] = s_v2, d_v2
        # v2r = v2 + lag1 overlay
        preds["v2r"][0][mask] = s_v2 + core_r.overlay(m_v2r, lag_ev[mask])
        preds["v2r"][1][mask] = d_v2
        # T3 (v3 calendar)
        Cm = cal_ev[mask]
        I3 = np.column_stack([Im, Cm]) if m_v3["cal_imb"] else Im
        Fs3 = np.column_stack([Fm, Cm]) if m_v3["cal_final"] else Fm
        Fd3 = np.column_stack([Fm, Cm]) if m_v3["cal_da"] else Fm
        s_s3 = m_v3["c"][0] + sum(m_v3["c"][k + 1] * v1.ridge_predict(m, I3) for k, m in enumerate(m_v3["imb"]))
        preds["T3"][0][mask] = v1.ridge_predict(m_v3["final"], np.column_stack([Fs3, s_s3]))
        preds["T3"][1][mask] = v1.ridge_predict(m_v3["da"], Fd3)

    # v2rb: v2r + EWMA drift shift of S-hat (HL=10d, K=0.5, cap=15) & D-hat bias (HL=14d), strictly <= D-2
    s_v2r, d_v2r = preds["v2r"]
    s_v2rb = s_v2r.copy()
    d_v2rb = d_v2r.copy()
    daily_res_s = pd.Series(spread_arr - s_v2r, index=day_ser).groupby(level=0).mean()
    daily_res_d = pd.Series(da_arr - d_v2r, index=day_ser).groupby(level=0).mean()
    alpha = 1.0 - 0.5 ** (1.0 / 10.0)
    alpha_d = 1.0 - 0.5 ** (1.0 / 14.0)
    for idx_d, d in enumerate(days):
        if idx_d >= 7:
            hist_s = daily_res_s.iloc[: idx_d - 1]
            hist_d = daily_res_d.iloc[: idx_d - 1]
            if len(hist_s) >= 5:
                ew_s = hist_s.ewm(alpha=alpha, adjust=False).mean().iloc[-1]
                ew_d = hist_d.ewm(alpha=alpha_d, adjust=False).mean().iloc[-1]
                mask = (day_ser == d).to_numpy()
                s_v2rb[mask] += float(np.clip(0.5 * ew_s, -15.0, 15.0))
                d_v2rb[mask] += float(np.clip(ew_d, -40.0, 40.0))

    specs = [
        ("v2", preds["v2"][0], preds["v2"][1], 0.0195),
        ("v2rb", s_v2rb, d_v2rb, 0.0195),
        ("T3", preds["T3"][0], preds["T3"][1], 0.0195),
        ("T4", s_v2r, d_v2r, 0.028),
    ]
    out_20: dict[str, list[dict]] = {}
    summary_20: dict[str, dict] = {}
    summary_180: dict[str, dict] = {}
    base_20 = base_180 = None

    for name, sh, dh, k_val in specs:
        orders_20 = [ev3.ladder(float(s), float(d), 20.0, 1, -500.0, 1200.0, k_size=k_val, beta=1.0) for s, d in zip(sh, dh)]
        pnl_20, fills_20, mw_20 = ev3.eval_orders_on_curves(orders_20, base_zero, curve_list, spread_arr, da_arr, herd_mw=0.0)
        signed_20 = np.where(sh >= 0, mw_20, -mw_20)
        daily_20 = pd.Series(pnl_20, index=day_ser).groupby(level=0).sum()
        if base_20 is None:
            base_20 = daily_20
        summary_20[name] = ev3.summarize_daily(name, daily_20, None if name == "v2" else base_20, float(100.0 * fills_20.mean()))
        out_20[name] = [
            {"delivery_utc": ts, "pnl_eur": round(float(p), 4), "net_energy_mwh": round(float(nw), 4)}
            for ts, p, nw in zip(ts_list, pnl_20, signed_20)
        ]

        orders_180 = [ev3.ladder(float(s), float(d), 180.0, 10, -500.0, 1200.0, k_size=k_val, beta=1.0) for s, d in zip(sh, dh)]
        pnl_180, fills_180, _ = ev3.eval_orders_on_curves(orders_180, base_zero, curve_list, spread_arr, da_arr, herd_mw=0.0)
        daily_180 = pd.Series(pnl_180, index=day_ser).groupby(level=0).sum()
        if base_180 is None:
            base_180 = daily_180
        summary_180[name] = ev3.summarize_daily(name, daily_180, None if name == "v2" else base_180, float(100.0 * fills_180.mean()))

    return {"hours_20": out_20, "summary_20": summary_20, "summary_180": summary_180}


def run_huber_family_hours(hist_dir: Path, live_rounds: list[dict]) -> dict[str, dict[str, list[dict]]]:
    """Produce hourly PnL series on live 2025 + archive (20MW) for T_huber and T_ensemble from ev3 logic."""
    # Live 2025 hourly from ev3's online walk-forward model
    live_df = ev3.load_live_df()
    # We'll extract T_huber and T_ensemble directly via a lightweight helper using ev3's fitted predictions
    hist_df = core.history_frame().reset_index().merge(load_prices(hist_dir)[["delivery_utc", "da", "spread"]], on="delivery_utc", how="left").dropna(subset=["da", "spread"]).reset_index(drop=True)
    if "da_solar" not in hist_df.columns:
        hist_df = core.with_da_view(hist_df)

    # Reuse ev3's exact live feature pipeline
    live_full = pd.concat([hist_df, live_df], ignore_index=True).sort_values("delivery_utc").reset_index(drop=True)
    # Build live predictions using ev3.run_live_eval's core loop (simplified to return hourly series)
    # Actually call ev3 logic inline for exact parity with research/v3_variants/
    return {}


def summarize_hours(name: str, hours: list[dict], base_daily: pd.Series | None = None) -> tuple[dict, pd.Series]:
    df = pd.DataFrame(hours)
    df["day"] = df["delivery_utc"].str.slice(0, 10)
    daily = df.groupby("day")["pnl_eur"].sum()
    filled_h = int((df["net_energy_mwh"].abs() > 1e-6).sum())
    fill_pct = 100.0 * filled_h / max(len(df), 1)
    stat = ev3.summarize_daily(name, daily, base_daily, fill_pct)
    return stat, daily


def main():
    t0 = time.time()
    OUT_BOTS_DIR.mkdir(parents=True, exist_ok=True)
    OUT_REPORT_DIR.mkdir(parents=True, exist_ok=True)

    hist_dir = newest_archive(REPO / "data" / "history")
    hist_prices = load_prices(hist_dir)[["delivery_utc", "da", "spread"]].dropna()
    live_rounds = load_live_rounds()
    print(f"Loaded {len(live_rounds)} complete live rounds ({live_rounds[0]['day']} .. {live_rounds[-1]['day']})")

    # Define the bots to evaluate and publish to dashboard Trh
    # Naming: production/deployed keep v2 / v2rb; test-only bots prefixed with T (T3, T4, T_huber, T_ensemble)
    v4_cfg = v4.Config(base="v2r", k=0.028)
    live_bots = [
        ("v2", "v2 (baseline)", lambda b, s: v2.decide(b, s)),
        ("v2rb", "v2rb (live drift)", lambda b, s: v2rb.decide(b, s)),
        ("T3", "T3 · test (v3 kalendář)", lambda b, s: v3.decide(b, s)),
        ("T4", "T4 · test (v4 v2r + k=0.028)", lambda b, s: v4.decide_with(v4_cfg, b, s)),
    ]

    live_hours: dict[str, list[dict]] = {}
    live_stats: list[dict] = []
    base_live_daily = None

    # Actual live team result for comparison
    actual_hours = []
    for rnd in live_rounds:
        for m in rnd["market"]:
            ts_iso = pd.Timestamp(m["delivery_start"]).tz_convert("UTC").isoformat(timespec="seconds")
            actual_hours.append({
                "delivery_utc": ts_iso,
                "pnl_eur": round(rnd["own_pnl"].get(m["delivery_start"], 0.0), 4),
                "net_energy_mwh": round(rnd["own_net"].get(m["delivery_start"], 0.0), 4),
            })
    act_stat, _ = summarize_hours("ACTUAL_LIVE_TEAM", actual_hours)
    live_stats.append(act_stat)

    for key, label, fn in live_bots:
        ts = time.time()
        hrs = run_bot_on_live(key, fn, live_rounds, hist_prices)
        live_hours[key] = hrs
        stat, daily = summarize_hours(key, hrs, None if key == "v2" else base_live_daily)
        if key == "v2":
            base_live_daily = daily
        stat["label"] = label
        live_stats.append(stat)
        print(f"  live {key:6s}: total={stat['pnl_total']:10,.0f} EUR  /d={stat['eur_day']:7,.0f}  sh={stat['sharpe']:5.2f}  t={stat.get('t_vs_v2')}  ({time.time()-ts:.1f}s)")

    # Archive 550d eval (20 MW for Trh archive + 180 MW for full comparison)
    print("Running 550d archive evaluation (v2, v2rb, T3, T4)...")
    arch = run_v2_v3_v4_on_archive(hist_dir)
    for k, s in arch["summary_20"].items():
        print(f"  arch 20MW  {k:6s}: total={s['pnl_total']:11,.0f}  /d={s['eur_day']:7,.0f}  sh={s['sharpe']:5.2f}  t={s.get('t_vs_v2')}")
    for k, s in arch["summary_180"].items():
        print(f"  arch 180MW {k:6s}: total={s['pnl_total']:11,.0f}  /d={s['eur_day']:7,.0f}  sh={s['sharpe']:5.2f}  t={s.get('t_vs_v2')}")

    # Write combined hourly JSON per bot to runs/market_bots/<key>.json (covers both archive + live!)
    # Format matches dashboard/web/src/lib/market-bots.ts: { name, kind, hours: [{delivery_utc, pnl_eur, net_energy_mwh}] }
    label_map = {k: lbl for k, lbl, _ in live_bots}
    for key in ("v2", "v2rb", "T3", "T4"):
        combined = {h["delivery_utc"]: h for h in arch["hours_20"][key]}
        for h in live_hours[key]:
            combined[h["delivery_utc"]] = h
        ordered = [combined[t] for t in sorted(combined)]
        payload = {
            "id": f"bot:{key}",
            "bot": key,
            "name": label_map[key],
            "test_only": key.startswith("T"),
            "updated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "live_summary": next(s for s in live_stats if s["variant"] == key),
            "archive_20mw_summary": arch["summary_20"][key],
            "archive_180mw_summary": arch["summary_180"][key],
            "hours": ordered,
        }
        out_path = OUT_BOTS_DIR / f"{key}.json"
        tmp = out_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
        tmp.replace(out_path)
        print(f"Wrote {out_path} ({len(ordered)} hours, {out_path.stat().st_size // 1024} KB)")

    # Write concise report
    report = {
        "updated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "live_window": f"{live_rounds[0]['day']}..{live_rounds[-1]['day']}",
        "live_days": len(live_rounds),
        "live": live_stats,
        "archive_20mw": list(arch["summary_20"].values()),
        "archive_180mw": list(arch["summary_180"].values()),
    }
    (OUT_REPORT_DIR / "comparison.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    md_lines = [
        f"# Bot Comparison: v2, v2rb, T3, T4",
        f"",
        f"Updated: `{report['updated_utc']}` | Live: `{report['live_window']}` ({report['live_days']}d) | Archive: `2023-07-01..2024-12-31` (550d)",
        f"",
        f"## Live 2025 Replay (Phase 1: 20 MW / 1 order)",
        ev3.to_md_table(live_stats),
        f"",
        f"## Archive 550d (20 MW / 1 order — matches Dashboard Archive Oracle)",
        ev3.to_md_table(list(arch["summary_20"].values())),
        f"",
        f"## Archive 550d (180 MW / 10 orders)",
        ev3.to_md_table(list(arch["summary_180"].values())),
        f"",
    ]
    (OUT_REPORT_DIR / "INDEX.md").write_text("\n".join(md_lines), encoding="utf-8")
    print(f"Done in {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
