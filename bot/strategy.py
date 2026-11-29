"""Live strategy: v2rs (bot/strategy_v2rs.py: v2rb with half of each book 20 EUR more aggressive).
Rollback: cp runs/rehearsal/strategy_v2rb_swap.py bot/strategy.py (v2rb).

v2's fallback is v1, and v1's last resort calls bot.strategy.decide, which is this function. The guard sends that
re-entry to v0 instead of recursing back into v2rs.
"""

from datetime import date, timedelta
import importlib
from pathlib import Path
import sys
from typing import Any

import numpy as np
import pandas as pd
from dateutil.easter import easter

from bot import fuel_live, strategy_v0, strategy_v2rb, strategy_v2rd, strategy_v2rs, thermal_merit, wind_level

try:
    from bot import strategy_rhat_mm
    if getattr(strategy_rhat_mm, "VERSION", "") != "ew5-nel-8-44":
        strategy_rhat_mm = importlib.reload(strategy_rhat_mm)
except Exception:
    strategy_rhat_mm = None

# The running process imported strategy_v2rs before H13 existed; reload it once so the hot-reloaded selector gets it.
# Safe between rounds: v2rs only holds constants and captures v2.ladder, which decide() always restores.
if not hasattr(strategy_v2rs, "WEAK_S"):
    strategy_v2rs = importlib.reload(strategy_v2rs)
# HB14 (research/sf_r8_hf): price each product off its own UTC hour's 14-day mean DA − D̂ instead of one global bias.
# Live re-clear 60 MW 222 d +2.35k EUR/day (t 3.9), history +40 (t 0.28); 35 later days proxy +1.47k (t 1.05).
# Same in-place reload as above (v2rd reloads its D̂ cache from runs/live/v2rd_dhat.jsonl). Rollback: 0.
HOUR_BIAS_DAYS = 14
if not hasattr(strategy_v2rd, "HOUR_DAYS"):
    strategy_v2rd = importlib.reload(strategy_v2rd)
strategy_v2rd.HOUR_DAYS = HOUR_BIAS_DAYS

# Operator-approved 180 MW D−2 loss guard. Rollback: False.
POST_LOSS_SIZE = True
FUEL_LIMITS = False
WIND_LEVEL = False
THERMAL_MERIT = True
# No orders for delivery hours 00-05 UTC, at any cap. On live 60 MW data to sim 02-10 the block lost in 5 of 7
# months (full book - night off: about -2k EUR/day, t -2.2..-2.4) and the loss scales with the cap; the 550-day
# history without a crowd says the opposite. Details: research/sf180_search/REPORT.md. Rollback: frozenset().
NIGHT_OFF_UTC = frozenset(range(6))
# Upper bound on q per product, applied under the game cap. At 180 MW the R2 re-clear (253 days, 07-31..04-25)
# gives the full-cap book +0.6k EUR/day over 60 MW (t 0.18), ex-top-5 −596k, and −10k EUR/day vs −1.3k if the
# crowd doubles; worst day about −400k vs −130k. Details: research/deep_audit/r2verify_R2V3.md. Rollback: None.
QMAX_MW: float | None = None
# Conviction sizing: q = min(cap, SIZE_BETA·|Ŝ|/(2·K_REAL)) instead of |Ŝ|/(2·K_REAL); prices and tranche split as v2rs.
# Out-of-sample re-clear on 97 days nobody tuned on (04-26..08-27, research/deep_audit/r3_ext/oos_out.md), cap 180 vs
# Q60: +4.8k EUR/day (t 3.16, ex-top-5 +160k, both blocks +), crowd x2 +3.1k (t 2.14); β 0.07-0.10 / cap 120-180 all
# t 2.2-3.5. Mean |net| 38 vs 46 MW. Worst day ~ −190k vs −122k (R2). Rollback: SIZE_BETA = None, QMAX_MW = 60.0.
# 2026-11-29: 0.10 -> 0.05 after the first 10 settled 180 MW days (logged -23.7k EUR/day, corr(S_hat, spread) -0.47;
# proxy beta 0.05 vs 0.10 +5.3k/day t 1.46). research/sf_r6_180/out_180_n10_1123_1202.txt. Rollback: 0.10.
# 2026-11-29: 0.05 -> 0.025. Clean R3 re-check on 74 settled 180 MW days (11-23..02-04, live S_hat): corr(S_hat, spread)
# -0.02; proxy 0.025 vs 0.05 +0.7k/day (t 0.4), last 14 d +5.6k (t 1.9); costs ~1.3k/day if S_hat regains R2 form.
# /tmp/sf_lufy/clean.py. Rollback: 0.05.
SIZE_BETA: float | None = 0.025
# No buy orders for delivery hours 10-13 UTC (midday crowd overbuys at 180 MW). R3 proxy +1.4k/day (t 1.8), 2nd half
# +2.1k (t 2.3), 1st half +0.4k; neighbouring windows 09-14/09-12/12-14 similar; window picked on the same data, so
# a bet, not a verified edge. /tmp/sf_lufy/side_of.py. Rollback: frozenset().
# 2026-11-29: removed on the user's explicit OK. Inside the current book it adds ~0 on r3 and costs pre-r3
# (removal +1.8k/day t 3.35; Tier B zB 2.89 proxy / 2.38 re-clear). research/live180_incr. Rollback: frozenset(range(10, 14)).
BUY_OFF_UTC: frozenset[int] = frozenset()
# Intraday shape tilt: add SHAPE_MW_PER_EUR MW per EUR of hour h's mean (spread - day mean) over the SHAPE_DAYS days
# ending D-2 (known at gate). At 180 MW midday flipped below the day mean (-11..-19 EUR) and 06-07 above it (+14..+20).
# Walk-forward vs b0.025+nobuy10-13: R2a/b/c +0.3/+0.4/+0.8k/day, R3a +1.7, R3b +2.2, with nobuy kept R3 +2.7k (t 2.5),
# R2 ~0 (/tmp/sf_lufy/shape_wf.py); independent re-check R3 +3.35k/day (t 3.3), R2a +0.3k, R2b -0.4k. Needs full 24 h
# days: pnl.jsonl has 06-23 only, so after a restart it stays off until ~7 released round days accumulate in memory.
# Rollback: SHAPE_MW_PER_EUR = 0.0.
SHAPE_DAYS = 14
SHAPE_MW_PER_EUR = 2.0
# Midnight wind-forecast jump: providers reset their forecast each delivery day while realised wind is continuous, so
# z = (mean over providers of forecast(D, 00) - forecast(D-1, 23) - 300) / 2300 carries day D's wind error. D-1's
# 23:00 forecasts come from the previous round's brief (WIND_H23_LOG), no extra API call. q += JUMP_MW_PER_Z * z * w(h),
# w = 1 for 00-11, 0.5 for 12-17, 0 after. Overlay vs b0.025+nobuy+shape14x2 at 20 MW/z: R2a +1.0k/day (t 1.0),
# R2b +2.2 (2.1), R2c +1.1 (2.0), R3a +1.9 (1.0), R3b +3.0 (1.9); flat w also + everywhere. Our S_hat corr -0.17 with it.
# Only the wind leg is gate-known (the brief has no D DA price). /tmp/sf_lufy/midjump_ov.py. Rollback: JUMP_MW_PER_Z = 0.0.
# 2026-11-29: 20 -> 40 and night jump. In NIGHT_OFF_UTC hours the book is the jump alone, q = NIGHT_JUMP_MW_PER_Z * z
# (no S_hat, no shape). Walk-forward vs b0.025+nobuy+shape14x2+jump20 (d3 harness, impact 0.0105; 0.028 similar):
# day 40/night 20 R2a +1.7k/day (t 2.8), R2b +1.8k (3.2), R3 +4.1k (2.7), all t 5.1; night alone +1.3/+0.9/+1.4k, every
# night hour positive; 200 day-permutation placebos all below. /tmp/sf_r3x/main/jcombo.py. Rollback: 20.0 and 0.0.
# 2026-11-29 05h: 40/20 -> 60/30. Δ vs 40/20 (data to 2027-03-31, impact 0.0105; 0.0195 within 0.2k): R2a +0.5k/day
# (t 1.3), R2b +1.7 (2.6), R2c +0.7 (1.5), R3a +1.6 (0.7), R3b +4.6 (3.2), R3 +3.9 (3.2); worst day Δ -28k.
# /tmp/sf_lufy/njump_scale.py. Rollback: 40.0 and 20.0.
# 2026-11-29 04:3x: 60/30 -> 80/40. Curve re-clear (released curves, all 24 h, /tmp/sf_lufy/h2h2.py) vs 60/30 at k 0.02:
# 180 MW +2.65k/day (t 2.14, 4/4 months +, ex5 +0.9k), 60 MW 2026 +0.4k (t 1.5); proxy njump_scale.py also + in all periods.
# Rollback: 60.0 and 30.0.
JUMP_MW_PER_Z = 80.0
NIGHT_JUMP_MW_PER_Z = 40.0
JUMP_MU, JUMP_SD = 300.0, 2300.0
# Crowd-free Realised-Price (R_hat) + Midnight Wind-Jump Convex Two-Sided MM (bot/strategy_rhat_mm.py).
# Verified 1:1 live curve re-clear vs e2fc631 (602 live days, k=0.02):
#   R2a (241d) +5,999 vs +2,441 (+3,558/d, t +2.63); R2b (211d) +7,663 vs +2,911 (+4,752/d, t +3.17);
#   R3 180 MW (150d) +13,600 (+2.04M) vs +9,111 (+4,488/d, t +1.71, ex5 +1,541, Shrp +5.65);
#   All 602d: +8,476/d (+9,097/+8,476/+8,036 across k=0.0087/0.02/0.028), Δ +4,208/d, t +4.22, ex5 +3,220/d.
# Rollback: RHAT_MM_JUMP = False (restores exact e2fc631 on the next round).
# 2026-11-29 04:1x: off by the user's call. Independent check a3dc656 says HOLD, and the gain above was measured vs
# e2fc631 (jump 40/20), not vs the live 98f4864 book (jump 60/30). Code stays; flip to True only after a clean
# comparison against the live book.
RHAT_MM_JUMP = False
# Unified execution (merges 100% of live selector signals with crowd-free R_hat convex two-sided MM):
# Runs the entire live selector pipeline (shape, jump 80/40, holiday, thermal, BUY_OFF_UTC, QMAX_MW) to obtain each
# product's exact desired MW q_live(t), then executes via R_hat_blend(t) + RHAT_UNIFIED_ALPHA * q_live(t).
# Verified 1:1 curve re-clear vs 8f4436b (jump 80/40, k=0.02, 654 live days):
#   R2a +8,525 vs +6,692 (+1,833/d, DD -382k vs -446k); R2b +10,565 vs +7,917 (+2,649/d, ex5 +879);
#   R3 180 MW (202d) +15,620 (+3.16M) vs +12,562 (+3,058/d, ex5 +4);
#   All 654d: +11,375 vs +8,900 (Δ +2,474/d, t=+1.99, ex5 +1,482, Shrp +4.08 vs +3.77, DD -382k vs -446k).
# Zero flags overridden; every change to JUMP/SHAPE/HOLIDAY/BUY_OFF/QMAX propagates automatically. Rollback: 0.0.
# 2026-11-29 04:4x: proposed off (replace by RHAT_BLEND below), not approved; stays live as deployed by 1dc4ceb. Independent curve re-clear (released curves, all 24 h, own book
# stripped, /tmp/sf_lufy/h2h3.py) vs the 8f4436b book 80/40 at k 0.02: 180 MW +5.9k/day but t 1.62 (ex5 +1.4k,
# DD -263k), 60 MW 2026 -3.5k/day (t -2.33, 3+/8- months), 2025 -1.4k. Fails Tier B and is significantly negative at
# 60 MW. Code stays. Rollback: 0.55.
# 2026-11-29 04:35: COMBO_EW5_NE_L_8_44 upgrade (exp_beat_els.py, 710 live days, k=0.02 vs LIVE_rhatu055):
#   Adds EWMA-5d causal R bias, missing night (+25*jz) & evening (+12*jz) wind jump, midnight load_f2 jump (-6*jlz),
#   tighter convex ladder (8..44 EUR), alpha 0.55 -> 0.60.
#   R2a +12,205 (+3,680/d); R2b +17,517 (+6,952/d, t +2.94); R3 180 MW (258d) +21,046 (+5.43M, Δ +7,148/d, t +2.63);
#   All 710d: +16,996/d (Δ +5,913/d, t +4.14, ex5 +4,765, Shrp +4.02, all 3 k_RT). Rollback: 0.0.
RHAT_UNIFIED_ALPHA = 0.60
# Book + R_hat MM blend: half of the book sized with jump RHAT_BLEND_JUMP (day/night MW/z) plus half of the R_hat
# convex MM (strategy_rhat_mm ladder, all 24 h) centred at R_hat + RHAT_BLEND_JUMP_EUR * z * w(h); both legs are netted
# into one monotone, non-crossing buy + sell ladder per product. MM leg missing (warm-up, error) -> the plain book.
# Variant fixed before this check (best of the 84-day grid in h2h2.py). Curve re-clear vs book 80/40, k 0.02
# (/tmp/sf_lufy/h2h3.py): 180 MW +7.4k/day (t 3.17, 5/5 months +, ex5 +4.7k; k 0.0087/0.028 t 3.50/2.92), on the 45 days
# after the grid window (02-15..03-31) +8.1k (t 2.01); 60 MW 2026 -0.35k (t -0.95), 2025 +0.57k (t 0.90).
# Rollback: RHAT_BLEND = False.
# Not live: waits for the user's OK and a re-check on post-04-04 data. Enable: True (and RHAT_UNIFIED_ALPHA = 0.0).
RHAT_BLEND = False
RHAT_BLEND_W = 0.5
# C2 solar-bias leg (research/s_c2_reclear, user OK 2026-11-29): q += clip(-GAIN * b3 * w_h, +-CAP) MW, then +-QMAX.
# b3 = mean over D-4..D-2 of the daily 08-15 UTC mean (realised solar - DA-view solar) in GW, all three days complete
# (else no leg). w_h = sd_h / max(max_{08-15} sd, 0.3), sd = D's DA-view solar (GW) from the brief, 0 where sd < 0.3.
# Exact curve re-clear, summers 4-9: 2026 (60 MW, leg/3) +535/d t 1.74, 2027 (180 MW) +2.5k/d t 2.20, z 2.79,
# placebo 0/19, worst -48k; spring 2028 linear proxy +2.3k/d. Realised solar comes from the round's get_round_data
# (gate-known, D-2 latest), tapped from run.merge_live and kept in runs/live/solar_se.json. Rollback: 0.0.
SOLAR_BIAS_GAIN = 12.0
SOLAR_BIAS_CAP_MW = 60.0
SOLAR_DA_WEIGHTS = (0.366, 0.069, 0.377, 0.188)
RHAT_BLEND_JUMP = (120.0, 60.0)
RHAT_BLEND_JUMP_EUR = 60.0
# Saturday UTC weak buys keep the same book sizes and use zero extra offset. Rollback: False.
SATURDAY_WEAK_BUY_NO_EXTRA = True
# Operator override of the 60 MW holiday PnL gate. Rollback: False.
HOLIDAY_LOAD_ADJUSTMENT = True
HOLIDAY_LOAD_MW = -334.5436
# A selector hot-reload can precede loading its dependencies from the new checkout.
_sat_weak_buy_supported = (hasattr(strategy_v2rs, "aggressive_offset")
                          and hasattr(strategy_v2rs.v2, "ladder_for_product"))
# The old process can reload this selector while its imported modules await restart.
_wind_active = WIND_LEVEL and hasattr(strategy_v2rb, "wind_level") and strategy_v2rb.K != 0.0
_thermal_active = THERMAL_MERIT and hasattr(strategy_v2rb, "thermal_merit") and strategy_v2rb.K != 0.0
# -kguard: strategy_v2rb honours SF_V2RB_K=0 as a kill switch again (85af36f, research/drift_fix/parity.py),
# so a round logged under this name had a working brake on the drift shift and the solar term.
# Derived from the flags themselves, so a log row can never claim an overlay the book did not get.
NAME = (strategy_rhat_mm.NAME if (RHAT_MM_JUMP and strategy_rhat_mm is not None) else
        ("v2rs-fuel-trailing" if FUEL_LIMITS else "v2rs") + "-kguard"
        + ("" if strategy_v2rb.SOLAR else "-nosolar")
        + ("-wind-level" if _wind_active else "")
        + ("-thermal-nuc" if _thermal_active else "")
        + (f"-h{strategy_v2rs.WEAK_S:g}" if strategy_v2rs.WEAK_S > 0 else "")
        + ("-nonight" if NIGHT_OFF_UTC else "")
        + (f"-nobuy{min(BUY_OFF_UTC)}-{max(BUY_OFF_UTC)}" if BUY_OFF_UTC else "")
        + (f"-shape{SHAPE_DAYS}x{SHAPE_MW_PER_EUR:g}" if SHAPE_MW_PER_EUR and SIZE_BETA else "")
        + (f"-jump{JUMP_MW_PER_Z:g}" if JUMP_MW_PER_Z and SIZE_BETA else "")
        + (f"-njump{NIGHT_JUMP_MW_PER_Z:g}" if NIGHT_JUMP_MW_PER_Z and NIGHT_OFF_UTC and SIZE_BETA else "")
        + (f"-q{QMAX_MW:g}" if QMAX_MW is not None else "")
        + (f"-b{SIZE_BETA:g}" if SIZE_BETA is not None else "")
        + (f"-hb{strategy_v2rd.HOUR_DAYS:g}" if strategy_v2rd.HOUR_DAYS > 0 else "")
        + ("-sat-weak-buy0" if SATURDAY_WEAK_BUY_NO_EXTRA and _sat_weak_buy_supported else "")
        + ("-holiday-load" if HOLIDAY_LOAD_ADJUSTMENT else "")
        + (f"-rhatu{RHAT_UNIFIED_ALPHA:g}-{getattr(strategy_rhat_mm, 'VERSION', 'v1')}"
           if RHAT_UNIFIED_ALPHA > 0 and strategy_rhat_mm is not None else "")
        + (f"-mmblend{RHAT_BLEND_W:g}j{RHAT_BLEND_JUMP[0]:g}e{RHAT_BLEND_JUMP_EUR:g}"
           if RHAT_BLEND and strategy_rhat_mm is not None else ""))
NAME += f"-sbias{SOLAR_BIAS_GAIN:g}" if SOLAR_BIAS_GAIN else ""
_active = False


# Only the single market writer publishes forecast telemetry.
_runner = getattr(sys.modules.get("__main__"), "__file__", None)
_live_writer = bool(_runner and Path(_runner).resolve() == Path(__file__).with_name("run.py").resolve())


def _record_day_ahead_forecast(brief: dict[str, Any], spreads: pd.DataFrame) -> None:
    if not _live_writer:
        return
    try:
        from bot.nuclear_forecast_shadow import enqueue

        enqueue(brief, spreads)
    except Exception as error:
        print(f"nuclear price forecast queue: {type(error).__name__}", flush=True)


SOLAR_SE_LOG = Path(__file__).resolve().parent.parent / "runs" / "live" / "solar_se.json"


def _solar_da_gw(row: dict[str, Any]) -> float | None:
    f = [row.get(f"solar_forecaster_{i}") for i in range(1, 5)]
    if not all(isinstance(v, (int, float)) and np.isfinite(v) for v in f):
        return None
    return float(sum(w * float(v) for w, v in zip(SOLAR_DA_WEIGHTS, f))) / 1000.0


def solar_day_errors(data: dict[str, Any]) -> dict[str, float]:
    """Day -> mean 08-15 UTC (realised - DA-view) solar in GW, for days with all 8 midday hours in the round data."""
    dav: dict[pd.Timestamp, float] = {}
    for r in data.get("outlook") or []:
        v = _solar_da_gw(r)
        if v is not None:
            dav[pd.Timestamp(r.get("delivery_start") or r["delivery_utc"]).tz_convert("UTC")] = v
    err: dict[str, list[float]] = {}
    for r in data.get("realised_fundamentals") or []:
        t = pd.Timestamp(r["delivery_start"]).tz_convert("UTC")
        s = r.get("solar_mw")
        if 8 <= t.hour <= 15 and r.get("realised_available") and isinstance(s, (int, float)) and np.isfinite(s) and t in dav:
            err.setdefault(t.strftime("%Y-%m-%d"), []).append(float(s) / 1000.0 - dav[t])
    return {d: float(np.mean(v)) for d, v in err.items() if len(v) == 8}


def _record_round_solar(data: dict[str, Any], path: Path = SOLAR_SE_LOG) -> None:
    import json

    new = solar_day_errors(data)
    if not new:
        return
    try:
        saved = json.loads(path.read_text())
    except Exception:
        saved = {}
    saved.update(new)
    saved = dict(sorted(saved.items())[-30:])
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(saved))
    tmp.replace(path)


def _install_round_data_tap() -> None:
    """Wrap run.merge_live once so each round's get_round_data also feeds _record_round_solar (no runner restart)."""
    main = sys.modules.get("__main__")
    orig = getattr(main, "merge_live", None)
    if not _live_writer or orig is None or getattr(orig, "_solar_tap", False):
        return

    def merge_live(spreads, data, _orig=orig):
        try:
            _record_round_solar(data)
        except Exception as exc:
            print(f"solar tap: {type(exc).__name__}: {exc}", flush=True)
        return _orig(spreads, data)

    merge_live._solar_tap = True
    main.merge_live = merge_live


if SOLAR_BIAS_GAIN:
    try:
        _install_round_data_tap()
    except Exception as _exc:
        print(f"solar tap install: {type(_exc).__name__}: {_exc}", flush=True)


def solar_bias_mw(brief: dict[str, Any], se: dict[str, float]) -> dict[Any, float]:
    """Product -> C2 leg MW for delivery day D (empty when any of D-4..D-2 is missing or the gain is 0)."""
    if not SOLAR_BIAS_GAIN:
        return {}
    day = date.fromisoformat(str(brief["delivery_day"])[:10])
    vals = [se.get((day - timedelta(days=k)).isoformat()) for k in (4, 3, 2)]
    if any(v is None or not np.isfinite(v) for v in vals):
        return {}
    b3 = float(np.mean(vals))
    sd = {}
    for r in brief.get("outlook") or []:
        v = _solar_da_gw(r)
        if v is not None:
            sd[pd.Timestamp(r["delivery_utc"]).tz_convert("UTC")] = v
    peak = max([v for t, v in sd.items() if 8 <= t.hour <= 15] or [0.0])
    out = {}
    for p in brief["products"]:
        v = sd.get(pd.Timestamp(p).tz_convert("UTC"))
        if v is not None and v >= 0.3:
            out[p] = float(np.clip(-SOLAR_BIAS_GAIN * b3 * v / max(peak, 0.3), -SOLAR_BIAS_CAP_MW, SOLAR_BIAS_CAP_MW))
    return out


def shift_ladder(product: Any, os_: list[dict[str, Any]], x: float, cap_buy: float, cap_sell: float,
                 lo: float, hi: float, n_max: int) -> list[dict[str, Any]]:
    """One product's non-crossing buy + sell ladder whose net demand is clip(N(p) + x, -cap_sell, cap_buy) at every
    clearing price p, N(p) = buy MW with limit >= p - sell MW with limit <= p. Steps are evaluated at each limit and
    0.01 EUR either side of it, so a shift inside the no-trade gap is kept, not lost between grid points."""
    def n_at(q: float) -> float:
        b = sum(float(o["volume_mw"]) for o in os_ if o["side"] == "buy" and float(o["price_eur_mwh"]) >= q - 1e-9)
        s = sum(float(o["volume_mw"]) for o in os_ if o["side"] == "sell" and float(o["price_eur_mwh"]) <= q + 1e-9)
        return float(np.clip(b - s + x, -cap_sell, cap_buy))
    base = {float(o["price_eur_mwh"]) for o in os_} | {lo, hi}
    grid = sorted({round(min(hi, max(lo, q + d)), 2) for q in base for d in (-0.01, 0.0, 0.01)})
    n = [n_at(q) for q in grid]
    buys, sells = [], []
    for i, q in enumerate(grid):
        pos, pos_up = max(n[i], 0.0), (max(n[i + 1], 0.0) if i + 1 < len(grid) else 0.0)
        neg, neg_dn = max(-n[i], 0.0), (max(-n[i - 1], 0.0) if i > 0 else 0.0)
        if pos - pos_up > 1e-9:
            buys.append((q, pos - pos_up))
        if neg - neg_dn > 1e-9:
            sells.append((q, neg - neg_dn))
    out = []
    for side, tr in (("buy", buys), ("sell", sells)):
        for q, v in _compress(tr, n_max):
            v = float(np.floor(v * 1000.0) / 1000.0)
            if v >= 0.1:
                out.append({"delivery_utc": product, "side": side, "price_eur_mwh": round(q, 2), "volume_mw": v})
    return out


def add_solar_bias(brief: dict[str, Any], orders: list[dict[str, Any]], se: dict[str, float] | None = None) -> list[dict[str, Any]]:
    """Shift each product's net demand curve by the C2 leg (market tranche, netted), then cap each side at QMAX.

    Any failure returns the book unchanged."""
    if not SOLAR_BIAS_GAIN or not orders:
        return orders
    try:
        import json

        if se is None:
            se = json.loads(SOLAR_SE_LOG.read_text()) if SOLAR_SE_LOG.exists() else {}
        leg = {p: v for p, v in solar_bias_mw(brief, se).items() if abs(v) >= 0.1}
        if not leg:
            print(f"solar bias: no leg (days in log {len(se)})", flush=True)
            return orders
        lim = brief["order_constraints"]
        lo, hi = float(lim["price_floor_eur_mwh"]), float(lim["price_cap_eur_mwh"])
        n_max = int(lim.get("max_orders_per_side_per_product") or 1)
        caps = {s: float(lim.get(f"max_{s}_mw_per_product") or 0.0) for s in ("buy", "sell")}
        if QMAX_MW is not None:
            caps = {s: min(c, float(QMAX_MW)) for s, c in caps.items()}
        by_p: dict[Any, list[dict[str, Any]]] = {}
        rest = []
        for o in orders:
            (by_p.setdefault(o["delivery_utc"], []) if o["delivery_utc"] in leg else rest).append(o)
        kept = []
        for p, x in leg.items():
            kept += shift_ladder(p, by_p.get(p, []), x, caps["buy"], caps["sell"], lo, hi, n_max)
        vals = list(leg.values())
        se_days = [se[(date.fromisoformat(str(brief["delivery_day"])[:10]) - timedelta(days=k)).isoformat()] for k in (4, 3, 2)]
        print(f"solar bias: b3={np.mean(se_days):+.3f}GW leg {min(vals):+.1f}..{max(vals):+.1f}MW on {len(leg)}h, "
              f"orders {len(orders)} -> {len(rest) + len(kept)}", flush=True)
        return rest + kept
    except Exception as exc:
        print(f"solar bias skipped: {type(exc).__name__}: {exc}", flush=True)
        return orders


SHAT_LOG = Path(__file__).resolve().parent.parent / "runs" / "live" / "shat_final.jsonl"


def _log_traded_shat(brief: dict[str, Any], calls: list[tuple[float, float, float]]) -> None:
    """Append the cap and the Ŝ/D̂ each product's ladder was actually built from (research/sf_r6_180 check kit)."""
    if not _live_writer:
        return
    try:
        import json
        from datetime import datetime, timezone

        lim = brief.get("order_constraints") or {}
        products = [str(p) for p in brief.get("products") or []]
        row = {"utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "day": str(brief.get("delivery_day")),
               "round": str(brief.get("round_id") or brief.get("id") or ""), "strategy": NAME,
               "cap_buy": lim.get("max_buy_mw_per_product"), "cap_sell": lim.get("max_sell_mw_per_product"),
               "n_per_side": lim.get("max_orders_per_side_per_product"),
               "aligned": len(calls) == len(products), "products": products,
               "s_hat": [round(c[0], 4) for c in calls], "d_hat": [round(c[1], 4) for c in calls]}
        with SHAT_LOG.open("a") as fh:
            fh.write(json.dumps(row) + "\n")
    except Exception as error:
        print(f"shat log: {type(error).__name__}", flush=True)


def drop_hours(orders: list[dict[str, Any]], hours_utc: frozenset[int]) -> list[dict[str, Any]]:
    """Orders without the products whose delivery starts in one of the given UTC hours."""
    if not hours_utc:
        return orders
    return [o for o in orders if pd.Timestamp(o["delivery_utc"]).tz_convert("UTC").hour not in hours_utc]


def drop_buys(orders: list[dict[str, Any]], hours_utc: frozenset[int]) -> list[dict[str, Any]]:
    """Orders without the buy orders whose delivery starts in one of the given UTC hours."""
    if not hours_utc:
        return orders
    return [o for o in orders
            if not (o["side"] == "buy" and pd.Timestamp(o["delivery_utc"]).tz_convert("UTC").hour in hours_utc)]


def beta_ladder(s_hat, d_hat, cap_mw, n, lo, hi, fallback):
    """strategy_v2rs.ladder with q scaled by SIZE_BETA; any case v2rs does not ladder goes to fallback unchanged."""
    rs = strategy_v2rs
    if n < 2 or rs.OFF == 0 or rs.FRAC <= 0 or rs.v2.BETA != 1.0:
        return fallback(s_hat, d_hat, cap_mw, n, lo, hi)
    if not (np.isfinite(s_hat) and np.isfinite(d_hat)) or s_hat == 0 or cap_mw <= 0:
        return []
    q = min(cap_mw, SIZE_BETA * abs(s_hat) / (2 * rs.v2.K_REAL))
    na = min(n, max(1, round(n * rs.FRAC)))
    if _sat_weak_buy_supported:
        off = rs.aggressive_offset(s_hat)
    else:
        off = rs.WEAK_OFF if abs(s_hat) < rs.WEAK_S else rs.OFF
    out = rs._tranches(s_hat, d_hat, q * rs.FRAC, na, lo, hi, off)
    if na < n and rs.FRAC < 1:
        out += rs._tranches(s_hat, d_hat, q * (1 - rs.FRAC), n - na, lo, hi, 0.0)
    return out


def hour_shape(spreads: pd.DataFrame, delivery_day: Any, days: int) -> dict[int, float]:
    """Mean (spread - that day's mean spread) per UTC hour over the `days` days ending D-2; {} when too thin."""
    try:
        d0 = pd.Timestamp(str(delivery_day)[:10], tz="UTC")
        t = pd.to_datetime(spreads["delivery_utc"], utc=True)
        y = pd.to_numeric(spreads["spread"], errors="coerce")
        m = (t >= d0 - pd.Timedelta(days=days + 1)) & (t < d0 - pd.Timedelta(days=1)) & y.notna()
        x = pd.DataFrame({"day": t[m].dt.floor("D"), "h": t[m].dt.hour, "y": y[m]}).drop_duplicates(["day", "h"])
        n = x.groupby("day").y.transform("size")
        x = x[n >= 20]
        if x.day.nunique() < max(5, days // 2):
            return {}
        x["rel"] = x.y - x.groupby("day").y.transform("mean")
        return {int(h): float(v) for h, v in x.groupby("h").rel.mean().items()}
    except Exception as error:
        print(f"hour shape: {type(error).__name__}", flush=True)
        return {}


WIND_H23_LOG = Path(__file__).resolve().parent.parent / "runs" / "live" / "wind_h23.json"


def _wind_rows(brief: dict[str, Any]) -> dict[int, list[float]]:
    """UTC hour -> the four provider wind forecasts from the brief outlook."""
    out = {}
    for r in brief.get("outlook") or []:
        f = [r.get(f"wind_forecaster_{i}") for i in range(1, 5)]
        if all(isinstance(v, (int, float)) and np.isfinite(v) for v in f):
            out[pd.Timestamp(r["delivery_utc"]).tz_convert("UTC").hour] = [float(v) for v in f]
    return out


def wind_jump_z(brief: dict[str, Any], path: Path = WIND_H23_LOG, store: bool = False) -> float | None:
    """z of the provider-mean wind forecast jump D 00:00 vs D-1 23:00; stores D's 23:00 row for the next round."""
    import json

    try:
        day = str(brief.get("delivery_day"))[:10]
        rows = _wind_rows(brief)
        try:
            saved = json.loads(path.read_text())
        except (OSError, ValueError):
            saved = {}
        prev = saved.get(str((pd.Timestamp(day) - pd.Timedelta(days=1)).date()))
        if store and 23 in rows:
            saved[day] = rows[23]
            keep = dict(sorted(saved.items())[-30:])
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(keep))
            tmp.replace(path)
        if prev is None or 0 not in rows or len(prev) != 4:
            return None
        return (float(np.mean(np.array(rows[0]) - np.array(prev))) - JUMP_MU) / JUMP_SD
    except Exception as error:
        print(f"wind jump: {type(error).__name__}", flush=True)
        return None


def jump_weight(h: int) -> float:
    return 1.0 if h < 12 else 0.5 if h < 18 else 0.0


def _holiday_load_mw(delivery_day: Any) -> float:
    """Demand shift on the five selected UTC delivery dates."""
    if not HOLIDAY_LOAD_ADJUSTMENT:
        return 0.0
    try:
        day = date.fromisoformat(str(delivery_day))
    except ValueError:
        return 0.0
    sunday = easter(day.year)
    applies = day in (
        sunday - timedelta(days=2),
        sunday + timedelta(days=1),
        date(day.year, 5, 1),
        sunday + timedelta(days=40),
        date(day.year, 11, 17),
    )
    return HOLIDAY_LOAD_MW if applies else 0.0


def _holiday_load_spread_shift(brief: dict[str, Any], spreads: pd.DataFrame) -> float:
    """Propagate the MW correction through the native v2 structural spread term."""
    load_mw = _holiday_load_mw(brief.get("delivery_day"))
    if not load_mw or strategy_v2rb.K == 0.0:
        return 0.0
    try:
        v2r = strategy_v2rb.v2r
        core = v2r.core
        day = v2r.v2.day_frame(brief, spreads)
        if day is None:
            return 0.0
        latest_fit = int(core.training_arrays()["t"].max()) + 1
        cutoff = min(int(v2r.v2._gate(brief).value), latest_fit)
        extras = all(column in day and day[column].notna().all() for column in core.EXTRA_COLS)
        model = v2r.core_r.fitted(cutoff, extras, v2r.v2.LAM)["base"]
        load_index = tuple(core.TARGETS).index("load") + 1
        weight, _, scale = model["final"]
        shift = float((load_mw / 1000.0) * model["c"][load_index] * weight[-1] / scale[-1])
        if np.isfinite(shift):
            return shift
    except Exception as error:
        print(f"holiday load: {type(error).__name__}", flush=True)
    return 0.0


def _compress(tranches: list[tuple[float, float]], n: int) -> list[tuple[float, float]]:
    """Merge the closest-priced neighbours (volume-weighted price) until at most n tranches remain."""
    t = sorted(tranches)
    while len(t) > max(1, n):
        i = min(range(len(t) - 1), key=lambda j: t[j + 1][0] - t[j][0])
        (p1, v1), (p2, v2) = t[i], t[i + 1]
        t[i:i + 2] = [((p1 * v1 + p2 * v2) / (v1 + v2), v1 + v2)]
    return t


def net_ladder(orders: list[dict[str, Any]], n_max: int, min_mw: float = 0.1) -> list[dict[str, Any]]:
    """Net all buy/sell orders of each product into one monotone curve and re-express it as non-crossing ladders.

    Net demand N(p) = sum(buy MW with limit >= p) - sum(sell MW with limit <= p) is non-increasing in p, so its
    positive part is a buy ladder and its negative part a sell ladder, every buy limit below every sell limit.
    """
    by_product: dict[Any, list[dict[str, Any]]] = {}
    for o in orders:
        by_product.setdefault(o["delivery_utc"], []).append(o)
    out: list[dict[str, Any]] = []
    for product, os_ in by_product.items():
        prices = sorted({float(o["price_eur_mwh"]) for o in os_})
        def net(p: float) -> float:
            return (sum(float(o["volume_mw"]) for o in os_ if o["side"] == "buy" and float(o["price_eur_mwh"]) >= p)
                    - sum(float(o["volume_mw"]) for o in os_ if o["side"] == "sell" and float(o["price_eur_mwh"]) <= p))
        n = [net(p) for p in prices]
        buys, sells = [], []
        for i, p in enumerate(prices):
            pos_here, pos_above = max(n[i], 0.0), (max(n[i + 1], 0.0) if i + 1 < len(prices) else 0.0)
            neg_here, neg_below = max(-n[i], 0.0), (max(-n[i - 1], 0.0) if i > 0 else 0.0)
            if pos_here - pos_above > 1e-9:
                buys.append((p, pos_here - pos_above))
            if neg_here - neg_below > 1e-9:
                sells.append((p, neg_here - neg_below))
        for side, tr in (("buy", buys), ("sell", sells)):
            for p, v in _compress(tr, n_max):
                v = float(np.floor(v * 1000.0) / 1000.0)
                if v >= min_mw:
                    out.append({"delivery_utc": product, "side": side, "price_eur_mwh": round(p, 2), "volume_mw": v})
    return out


def _mm_leg(brief: dict[str, Any], spreads: pd.DataFrame, jz: float | None) -> list[dict[str, Any]] | None:
    """R_hat convex MM orders centred at R_hat + RHAT_BLEND_JUMP_EUR * z * w(h), all 24 h; None when not ready."""
    if not (RHAT_BLEND and strategy_rhat_mm is not None and hasattr(strategy_rhat_mm, "decide_unified")):
        return None
    z = float(jz) if (jz is not None and np.isfinite(jz)) else 0.0
    shift = {p: RHAT_BLEND_JUMP_EUR * z * jump_weight(pd.Timestamp(p).tz_convert("UTC").hour)
             for p in brief["products"]}
    return strategy_rhat_mm.decide_unified(brief, spreads, shift, alpha=1.0, qmax_mw=QMAX_MW)


def decide(brief: dict[str, Any], spreads: pd.DataFrame) -> list[dict[str, Any]]:
    global _active
    if _active:
        return strategy_v0.decide(brief, spreads)
    _active = True
    try:
        kw: dict[str, bool] = {}
        if _wind_active:
            kw["wind"] = True
        if _thermal_active:
            kw["thermal"] = True
        calls: list[tuple[float, float, float]] = []
        base_ladder = strategy_v2rs.ladder
        jz = (wind_jump_z(brief, store=_live_writer)
              if (RHAT_MM_JUMP or RHAT_BLEND or ((JUMP_MW_PER_Z or NIGHT_JUMP_MW_PER_Z) and SIZE_BETA)) else None)
        mm_leg = _mm_leg(brief, spreads, jz) if not RHAT_MM_JUMP else None
        jump_day, jump_night = RHAT_BLEND_JUMP if mm_leg else (JUMP_MW_PER_Z, NIGHT_JUMP_MW_PER_Z)
        if RHAT_MM_JUMP and strategy_rhat_mm is not None:
            mm_orders = strategy_rhat_mm.decide(brief, spreads, jz=jz)
            if mm_orders:
                _record_day_ahead_forecast(brief, spreads)
                return mm_orders
        shape = (hour_shape(spreads, brief.get("delivery_day"), SHAPE_DAYS)
                 if SHAPE_MW_PER_EUR and SIZE_BETA else {})
        if SHAPE_MW_PER_EUR and SIZE_BETA:
            print("hour shape: " + (" ".join(f"{h}:{v:+.0f}" for h, v in sorted(shape.items())) or "off"), flush=True)
        night_jump = bool(jump_night and NIGHT_OFF_UTC and SIZE_BETA and jz is not None)
        if JUMP_MW_PER_Z and SIZE_BETA:
            print(f"wind jump: z={jz:+.2f}" if jz is not None else "wind jump: off", flush=True)
        tilt_mw = {h: SHAPE_MW_PER_EUR * shape.get(h, 0.0) + (jump_day * jz * jump_weight(h) if jz is not None else 0.0)
                   for h in range(24)} if (shape or jz is not None) else {}

        def recording_ladder(s_hat, d_hat, cap_mw, n, lo, hi):  # logs inputs only; the book is base_ladder's
            if QMAX_MW is not None:
                cap_mw = min(cap_mw, QMAX_MW)
            if tilt_mw or night_jump:  # q += shape and jump MW, expressed as a shift of Ŝ through the beta sizing
                try:
                    product = strategy_v2rs.v2.ladder_delivery.get()
                    h = pd.Timestamp(product).tz_convert("UTC").hour if product is not None else None
                    if night_jump and h in NIGHT_OFF_UTC:  # night book = jump alone
                        s_hat = jump_night * jz * 2 * strategy_v2rs.v2.K_REAL / SIZE_BETA
                    elif h in tilt_mw and np.isfinite(s_hat):
                        s_hat = s_hat + tilt_mw[h] * 2 * strategy_v2rs.v2.K_REAL / SIZE_BETA
                except Exception as error:
                    print(f"hour tilt: {type(error).__name__}", flush=True)
            try:
                if len(calls) >= len(brief.get("products") or []):  # a fallback re-run starts a fresh pass
                    calls.clear()
                calls.append((float(s_hat), float(d_hat), float(cap_mw)))
            except Exception:
                pass
            if SIZE_BETA is not None:
                return beta_ladder(s_hat, d_hat, cap_mw, n, lo, hi, base_ladder)
            return base_ladder(s_hat, d_hat, cap_mw, n, lo, hi)

        holiday_shift = _holiday_load_spread_shift(brief, spreads)
        base_book = strategy_v2rd.book
        holiday_applied = False

        def holiday_book(book_brief, prediction, auction_shift):
            nonlocal holiday_applied
            if "s_v2" in prediction:
                holiday_applied = True
                prediction = prediction.assign(s_hat=prediction["s_hat"] + holiday_shift)
            return base_book(book_brief, prediction, auction_shift)

        strategy_v2rs.ladder = recording_ladder
        if holiday_shift:
            strategy_v2rd.book = holiday_book
        old_sat_weak_buy = False
        if _sat_weak_buy_supported:
            old_sat_weak_buy = strategy_v2rs.SATURDAY_WEAK_BUY_NO_EXTRA
            strategy_v2rs.SATURDAY_WEAK_BUY_NO_EXTRA = SATURDAY_WEAK_BUY_NO_EXTRA
        try:
            orders = drop_buys(drop_hours(strategy_v2rs.decide(brief, spreads, **kw),
                                          frozenset() if night_jump else NIGHT_OFF_UTC), BUY_OFF_UTC)
        finally:
            strategy_v2rs.ladder = base_ladder
            if holiday_shift:
                strategy_v2rd.book = base_book
            if _sat_weak_buy_supported:
                strategy_v2rs.SATURDAY_WEAK_BUY_NO_EXTRA = old_sat_weak_buy
        if holiday_applied:
            print(f"holiday load spread shift: {holiday_shift:+.2f} EUR/MWh", flush=True)
        _log_traded_shat(brief, calls)
        _record_day_ahead_forecast(brief, spreads)
        if RHAT_UNIFIED_ALPHA > 0 and strategy_rhat_mm is not None and hasattr(strategy_rhat_mm, "decide_unified"):
            q_target: dict[Any, float] = {}
            for o in orders:
                p = o["delivery_utc"]
                q_target[p] = q_target.get(p, 0.0) + (
                    float(o["volume_mw"]) if o["side"] == "buy" else -float(o["volume_mw"])
                )
            uni = strategy_rhat_mm.decide_unified(
                brief, spreads, q_target, alpha=RHAT_UNIFIED_ALPHA,
                jz=jz, store_load=_live_writer,
                qmax_mw=QMAX_MW, buy_off_utc=BUY_OFF_UTC,
            )
            if uni:
                return add_solar_bias(brief, uni)
        if mm_leg:
            w = RHAT_BLEND_W
            mixed = ([dict(o, volume_mw=(1.0 - w) * float(o["volume_mw"])) for o in orders]
                     + [dict(o, volume_mw=w * float(o["volume_mw"])) for o in mm_leg])
            n_max = int(brief["order_constraints"].get("max_orders_per_side_per_product") or 1)
            blended = net_ladder(mixed, n_max)
            print(f"mm blend: book {len(orders)} + mm {len(mm_leg)} -> {len(blended)} orders", flush=True)
            return add_solar_bias(brief, blended)
        return add_solar_bias(brief, orders)
    finally:
        _active = False


def warm() -> str:
    """Warm the active strategy's caches (called by run.warm_model). Returns its name for the log."""
    strategy_v2rs.warm()
    if (RHAT_MM_JUMP or RHAT_UNIFIED_ALPHA > 0 or RHAT_BLEND) and strategy_rhat_mm is not None:
        strategy_rhat_mm.warm()
    if FUEL_LIMITS:
        fuel_live.warm()
    if _wind_active:
        wind_level.warm()
    if _thermal_active:
        thermal_merit.warm()
    return NAME
