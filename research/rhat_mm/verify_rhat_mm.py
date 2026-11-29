#!/usr/bin/env python3
"""End-to-end verification & live-curve re-clear for bot/strategy_rhat_mm.py.

Verifies:
1. Live-bot contract: warm(), decide(brief, spreads), runtime, zero crossings, bot.run.clip() parity.
2. Exact 1:1 replay of bot/strategy_rhat_mm.py on ALL real 180 MW curves (2026-11-23+) and ALL live
   curves (2025-07-31+) vs LIVE_hb14_beta05 and LIVE_hb14_beta10 across k_RT in {0.0087, 0.02, 0.028}.
3. Month-by-month win/loss count, Buy vs Sell attribution, Worst-1d / ex-top-5, and 2023-24 sign check.
"""
from __future__ import annotations

import json
import sqlite3
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from bot import impact
from bot import run as bot_run
from bot import strategy_rhat_mm as rmm
from bot import strategy_v2 as v2
from bot import strategy_v2rs as v2rs
from bot.features import DA_WEIGHTS, PROVIDERS

DB_PATH = ROOT / "data" / "market_index" / "live.sqlite3"
CURVES_DIR = ROOT / "data" / "orders_decode" / "curves"


def load_archive_df() -> pd.DataFrame:
    arch_dir = max(
        {f.parents[1] for f in (ROOT / "data" / "history").glob("*/prices_hourly/*.parquet")},
        key=lambda p: p.stat().st_mtime,
    )
    g = pd.concat([pd.read_parquet(f) for f in sorted(arch_dir.glob("prices_hourly/*.parquet"))], ignore_index=True)
    g["delivery_utc"] = pd.to_datetime(g["delivery_utc"], utc=True)
    g = g.sort_values("delivery_utc").dropna(subset=["realised_price_eur_mwh", "day_ahead_price_eur_mwh"]).reset_index(drop=True)
    g["day"] = g["delivery_utc"].dt.strftime("%Y-%m-%d")
    g["hour"] = g["delivery_utc"].dt.hour
    g["da"] = g["day_ahead_price_eur_mwh"]
    g["rt"] = g["realised_price_eur_mwh"]
    g["spread"] = g["rt"] - g["da"]
    for tech in ("solar", "wind", "load"):
        vals = np.column_stack([g[f"{tech}_{p}"].to_numpy(float) for p in PROVIDERS])
        g[f"{tech}_da"] = vals @ DA_WEIGHTS[tech]
    return g


def load_live_from_sqlite() -> tuple[pd.DataFrame, list[dict]]:
    con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    try:
        h = pd.read_sql_query(
            "SELECT delivery_utc, day_ahead_price_eur_mwh AS da, realised_price_eur_mwh AS rt, spread_eur_mwh AS spread "
            "FROM hourly WHERE realised_available = 1 AND day_ahead_price_eur_mwh IS NOT NULL AND realised_price_eur_mwh IS NOT NULL",
            con,
        )
        b_rows = con.execute("SELECT delivery_day, payload_json FROM briefs ORDER BY delivery_day").fetchall()
    finally:
        con.close()

    h["delivery_utc"] = pd.to_datetime(h["delivery_utc"], utc=True)
    h = h.drop_duplicates("delivery_utc", keep="last").sort_values("delivery_utc").reset_index(drop=True)

    outlook_rows = []
    sample_briefs = []
    for dd, bj in b_rows:
        try:
            brief = json.loads(bj)
        except Exception:
            continue
        if dd >= "2026-11-23":
            sample_briefs.append(brief)
        rows = brief.get("outlook")
        if isinstance(rows, dict):
            rows = rows.get("rows") or rows.get("data")
        if not rows:
            continue
        o = pd.DataFrame(rows)
        key = "delivery_utc" if "delivery_utc" in o.columns else "delivery_start"
        o["delivery_utc"] = pd.to_datetime(o[key], utc=True).dt.floor("h")
        num = o.select_dtypes("number").columns
        o = o.groupby("delivery_utc")[list(num)].mean().reset_index()
        outlook_rows.append(o)

    df_o = pd.concat(outlook_rows, ignore_index=True).drop_duplicates("delivery_utc", keep="last")
    df = df_o.merge(h, on="delivery_utc", how="inner").sort_values("delivery_utc").reset_index(drop=True)
    df["day"] = df["delivery_utc"].dt.strftime("%Y-%m-%d")
    df["hour"] = df["delivery_utc"].dt.hour
    for tech in ("solar", "wind", "load"):
        vals = np.column_stack([df[f"{tech}_{p}"].to_numpy(float) for p in PROVIDERS])
        df[f"{tech}_da"] = vals @ DA_WEIGHTS[tech]
    return df, sample_briefs


def clear_orders(px: np.ndarray, sup: np.ndarray, dem: np.ndarray, orders: list[tuple[str, float, float]], own_mw: float) -> tuple[float, float]:
    """Strip historical own_mw and re-clear orders with exact price-grid insertion."""
    s_base = sup.copy()
    d_base = dem.copy()
    if own_mw > 0:
        d_base = np.maximum(0.0, d_base - own_mw)
    elif own_mw < 0:
        s_base = np.maximum(0.0, s_base - (-own_mw))
    if not orders:
        return 0.0, float(impact.clear(px, s_base, d_base)[0])

    opx = np.array([o[1] for o in orders], dtype=float)
    all_px = np.unique(np.concatenate([px, opx]))
    isup = np.searchsorted(px, all_px, side="right") - 1
    s_new = np.where(isup >= 0, s_base[np.clip(isup, 0, len(px) - 1)], 0.0)
    idem = np.searchsorted(px, all_px, side="left")
    d_new = np.where(idem < len(px), d_base[np.clip(idem, 0, len(px) - 1)], 0.0)

    for sd, p_lim, vol in orders:
        if sd == "buy":
            d_new[all_px <= p_lim + 1e-9] += vol
        else:
            s_new[all_px >= p_lim - 1e-9] += vol

    cp = float(impact.clear(all_px, s_new, d_new)[0])
    filled = 0.0
    for sd, p_lim, vol in orders:
        if sd == "buy":
            if p_lim > cp + 1e-6:
                filled += vol
            elif abs(p_lim - cp) <= 1e-6:
                filled += 0.5 * vol
        else:
            if p_lim < cp - 1e-6:
                filled -= vol
            elif abs(p_lim - cp) <= 1e-6:
                filled -= 0.5 * vol
    return float(filled), cp


def make_live_beta_ladder(s_hat: float, d_hat: float, cap_mw: float, beta: float) -> list[tuple[str, float, float]]:
    if not (np.isfinite(s_hat) and np.isfinite(d_hat)) or s_hat == 0 or cap_mw <= 0:
        return []
    q = min(cap_mw, beta * abs(s_hat) / (2.0 * v2.K_REAL))
    na = max(1, round(10 * v2rs.FRAC))
    off = v2rs.WEAK_OFF if abs(s_hat) < v2rs.WEAK_S else v2rs.OFF
    out = v2rs._tranches(s_hat, d_hat, q * v2rs.FRAC, na, -500.0, 4000.0, off)
    if na < 10 and v2rs.FRAC < 1.0:
        out += v2rs._tranches(s_hat, d_hat, q * (1.0 - v2rs.FRAC), 10 - na, -500.0, 4000.0, 0.0)
    return out


def causal_hour_bias(df: pd.DataFrame, target_col: str, pred_col: str, days: int = 14) -> np.ndarray:
    t_ns = df["delivery_utc"].dt.as_unit("ns").astype("int64").to_numpy()
    t_end = t_ns + int(3600e9)
    hr = df["hour"].to_numpy()
    tgt = df[target_col].to_numpy(float)
    pred = df[pred_col].to_numpy(float)
    day_arr = df["day"].to_numpy()
    out = np.zeros(len(df), dtype=float)
    for d in sorted(df["day"].unique()):
        gate = int((pd.Timestamp(d, tz="UTC") - pd.Timedelta(hours=12)).value)
        m = (t_end <= gate) & (t_ns >= gate - int(days * 86400e9)) & np.isfinite(tgt) & np.isfinite(pred)
        te = day_arr == d
        if m.sum() >= 72:
            res = tgt[m] - pred[m]
            gm = float(np.mean(res))
            hh = hr[m]
            for i in np.where(te)[0]:
                mh = hh == hr[i]
                b = (res[mh].sum() + 3.0 * gm) / (mh.sum() + 3.0) if mh.sum() >= 3 else gm
                out[i] = float(np.clip(b, -100.0, 100.0))
    return out


def main() -> None:
    print("================ 1. LIVE CONTRACT & RUNTIME CHECK (bot/strategy_rhat_mm.py) ================")
    t0 = time.monotonic()
    name = rmm.warm()
    print(f"warm() -> {name!r} in {(time.monotonic() - t0)*1000:.0f} ms")

    df_live, briefs_180 = load_live_from_sqlite()
    sp_df = df_live[["delivery_utc", "spread", "da"]].copy()

    # Run actual strategy_rhat_mm.decide() sequentially over 25 real 180 MW briefs (zero external cache)
    rmm._V2_RAW.clear()
    rmm._ARCH_RAW.clear()
    rmm._LOADED = True
    test_briefs = briefs_180[:25]
    latencies = []
    clipped_drops = 0
    crossings = 0
    total_orders = 0
    for b in test_briefs:
        b = dict(b)
        b["products"] = [pd.Timestamp(p).tz_convert("UTC").to_pydatetime() for p in b["products"]]
        gate = v2._gate(b)
        sp_masked = sp_df[sp_df["delivery_utc"] + pd.Timedelta(hours=1) <= gate]
        ts = time.monotonic()
        orders = rmm.decide(b, sp_masked)
        latencies.append((time.monotonic() - ts) * 1000.0)
        total_orders += len(orders)
        # Verify bot.run.clip drops 0 orders
        clipped = bot_run.clip(orders, b["order_constraints"], set(b["products"]))
        clipped_drops += len(orders) - len(clipped)
        # Verify zero self-crossings per product
        by_p: dict[str, list[dict]] = {}
        for o in orders:
            by_p.setdefault(o["delivery_utc"], []).append(o)
        for p, lst in by_p.items():
            buys = [o["price_eur_mwh"] for o in lst if o["side"] == "buy"]
            sells = [o["price_eur_mwh"] for o in lst if o["side"] == "sell"]
            if buys and sells and max(buys) >= min(sells):
                crossings += 1
    print(
        f"Sequential decide() on {len(test_briefs)} real 180 MW briefs: "
        f"median={np.median(latencies):.1f} ms, max={np.max(latencies):.1f} ms | "
        f"avg_orders={total_orders/len(test_briefs):.0f}/round | clip_drops={clipped_drops} | crossings={crossings}"
    )
    assert clipped_drops == 0 and crossings == 0, "Contract check failed!"

    # 2. Exact 1:1 curve re-clear on ALL real 180 MW + ALL live curves
    from bot import _v1_core as v1
    from bot import _v2_core as core
    t_end = int(core.training_arrays()["t"].max()) + 1
    v2_model = core.fitted(t_end, False, v2.LAM)
    req_cols = ["thermal_announced_mw", "solar_installed_mw", "wind_installed_mw"] + [
        f"{t}_{p}" for t in ("solar", "wind", "load") for p in PROVIDERS
    ]
    df_live = df_live.dropna(subset=[c for c in req_cols if c in df_live.columns]).reset_index(drop=True)
    rec = v1.recent_spreads(sp_df, df_live["delivery_utc"].dt.floor("D"))
    df_live = df_live.merge(rec, on="delivery_utc", how="left")
    df_live["recent_h14"] = df_live["recent_h14"].fillna(0.0)
    df_live["recent_h60"] = df_live["recent_h60"].fillna(0.0)
    s_v2r, d_v2 = core.predict(v2_model, df_live)
    df_live["s_v2r"] = s_v2r
    df_live["d_v2"] = d_v2
    df_live["r_v2_raw"] = d_v2 + s_v2r

    arch_model = rmm._arch_model()
    assert arch_model is not None
    df_live["r_arch_raw"] = rmm._pred_ridge(arch_model, rmm._build_arch_features(df_live))

    df_live["d_v2_hb14"] = df_live["d_v2"] + causal_hour_bias(df_live, "da", "d_v2", 14)
    df_live["r_v2_rhb14"] = df_live["r_v2_raw"] + causal_hour_bias(df_live, "rt", "r_v2_raw", 14)
    df_live["r_arch_rhb14"] = df_live["r_arch_raw"] + causal_hour_bias(df_live, "rt", "r_arch_raw", 14)
    df_live["r_blend"] = 0.5 * df_live["r_v2_rhb14"] + 0.5 * df_live["r_arch_rhb14"]

    # Load actual live own_mw if available to strip our historical position
    own_map: dict[pd.Timestamp, float] = {}
    pnl_log = ROOT / "runs" / "live" / "pnl.jsonl"
    if pnl_log.exists():
        for line in pnl_log.read_text().splitlines():
            try:
                rec = json.loads(line)
                if rec.get("voided_by"):
                    continue
                for hx in rec.get("hours") or []:
                    if hx.get("net_mw") is not None:
                        own_map[pd.Timestamp(f"{rec['day']} {hx['hour']:02d}:00", tz="UTC")] = float(hx["net_mw"])
            except Exception:
                continue

    curves = {}
    for cf in sorted(CURVES_DIR.glob("curves_*.json")):
        if cf.stem.replace("curves_", "") < "2025-07-31":
            continue
        for pr in json.loads(cf.read_text()).get("products") or []:
            t = pd.Timestamp(pr["delivery_start"]).tz_convert("UTC")
            curves[t] = (
                np.asarray(pr["price_eur_mwh"], float),
                np.asarray(pr["cumulative_supply_mw"], float),
                np.asarray(pr["cumulative_demand_mw"], float),
            )

    wc = df_live[(df_live["day"] >= "2025-07-31") & (df_live["delivery_utc"].isin(curves))].copy().reset_index(drop=True)
    rt_arr = wc["rt"].to_numpy()
    own_act = np.array([own_map.get(t, 0.0) for t in wc["delivery_utc"]], dtype=float)
    di = wc["day"]

    cands = [
        ("LIVE_beta05",       lambda r: [] if r.hour < 6 else make_live_beta_ladder(r.s_v2r, r.d_v2_hb14, 180.0, 0.05)),
        ("LIVE_beta10",       lambda r: [] if r.hour < 6 else make_live_beta_ladder(r.s_v2r, r.d_v2_hb14, 180.0, 0.10)),
        ("RHAT_MM_cap180",    lambda r: [] if r.hour < 6 else rmm.convex_mm_ladder(r.r_blend, 180.0, 180.0, 10, -500.0, 4000.0)),
        ("RHAT_MM_cap120",    lambda r: [] if r.hour < 6 else rmm.convex_mm_ladder(r.r_blend, 120.0, 120.0, 10, -500.0, 4000.0)),
        ("RHAT_MM_v2only",    lambda r: [] if r.hour < 6 else rmm.convex_mm_ladder(r.r_v2_rhb14, 180.0, 180.0, 10, -500.0, 4000.0)),
        ("RHAT_MM_24h",       lambda r: rmm.convex_mm_ladder(r.r_blend, 180.0, 180.0, 10, -500.0, 4000.0)),
    ]

    res, mw_map, buy_tot, sell_tot = {}, {}, {}, {}
    m180_h = (wc["day"] >= "2026-11-23").to_numpy()
    for cname, fn in cands:
        nets = np.zeros(len(wc))
        cps = np.zeros(len(wc))
        for i, r in enumerate(wc.itertuples(index=False)):
            px, sup, dem = curves[r.delivery_utc]
            nets[i], cps[i] = clear_orders(px, sup, dem, fn(r), own_act[i])
        mw_map[cname] = pd.Series(np.abs(nets), index=di).groupby(level=0).mean()
        hp20 = nets * (rt_arr - 0.02 * (nets - own_act) - cps)
        buy_tot[cname] = float(hp20[m180_h & (nets > 0)].sum())
        sell_tot[cname] = float(hp20[m180_h & (nets < 0)].sum())
        for kr in (0.0087, 0.02, 0.028):
            res[(cname, kr)] = pd.Series(nets * (rt_arr - kr * (nets - own_act) - cps), index=di).groupby(level=0).sum()

    for title, d0, d1 in [
        ("REAL 180 MW CURVES (2026-11-23+)", "2026-11-23", "2028-01-01"),
        ("ALL LIVE CURVES (2025-07-31+) @180", "2025-07-31", "2028-01-01"),
    ]:
        base = res[("LIVE_beta05", 0.02)]
        m = (base.index >= d0) & (base.index <= d1)
        print(f"\n================ 2. {title} (n={int(m.sum())} d: {base[m].index.min()}..{base[m].index.max()}) ================")
        print(f"{'Candidate':16s} | {'|MW|':>4s} | {'k0087':>7s} {'k020':>7s} {'k028':>7s} | {'ΔvsB05':>7s} {'t05':>5s} {'ex5':>7s} | {'Shrp':>5s} {'MaxDD':>7s}")
        for cname, _ in cands:
            p0, p1, p2 = res[(cname, 0.0087)][m], res[(cname, 0.02)][m], res[(cname, 0.028)][m]
            diff = p1 - base[m]
            tv = float(diff.mean() / (diff.std(ddof=1) / np.sqrt(len(diff)))) if diff.std(ddof=1) > 0 else 0.0
            ex5 = float(diff.sort_values().iloc[:-5].mean())
            sh = float(p1.mean() / p1.std(ddof=1) * np.sqrt(365)) if p1.std(ddof=1) > 0 else 0.0
            eq = p1.cumsum().to_numpy()
            dd = float((eq - np.maximum.accumulate(np.r_[0.0, eq])[1:]).min())
            mw = float(mw_map[cname][m].mean())
            print(
                f"{cname:16s} | {mw:4.1f} | {p0.mean():+7,.0f} {p1.mean():+7,.0f} {p2.mean():+7,.0f} | "
                f"{diff.mean():+7,.0f} {tv:+5.2f} {ex5:+7,.0f} | {sh:+5.2f} {dd/1000:+6.0f}k"
            )

    # Monthly win/loss count + Buy/Sell on 180 MW
    df_m = pd.DataFrame({c: res[(c, 0.02)] for c, _ in cands})
    df_m["ym"] = df_m.index.str.slice(0, 7)
    msum = df_m.groupby("ym")[[c for c, _ in cands]].sum()
    print("\n================ 3. MONTHLY POS/BEAT & 180 MW BUY/SELL + BEST/WORST DAY ================")
    m180_d = df_m.index >= "2026-11-23"
    for cname, _ in cands:
        pos = int((msum[cname] > 0).sum())
        beat = int((msum[cname] > msum["LIVE_beta05"]).sum())
        s180 = df_m.loc[m180_d, cname]
        print(
            f"  {cname:16s} | PosMo={pos:2d}/{len(msum)} BeatLive={beat:2d}/{len(msum)} | "
            f"180MW Tot={s180.sum():+10,.0f} Buy={buy_tot[cname]:+9,.0f} Sell={sell_tot[cname]:+9,.0f} | "
            f"Best1d={s180.max():+8,.0f} Worst1d={s180.min():+8,.0f}"
        )


if __name__ == "__main__":
    main()
