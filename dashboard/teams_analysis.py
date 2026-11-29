"""Compare our team against all leaderboard teams per day and across multi-day windows.

Pure-Python (zero numpy/pandas) so it runs identically inside the slim Strategy Lab
Docker container (`--read-only` filesystem: uses in-memory TTL caching only).

Combines:
  1. Public per-round team PnL from `https://hackathon.ana.secfo.dev/screen/data`
  2. Local read-only SQLite live market index (`live.sqlite3`) for hourly spreads,
     own fills, MW limits, and fundamental spread decomposition.
"""

from __future__ import annotations

import json
import math
import os
import statistics
import time
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from threading import Lock
from typing import Any
from urllib.error import URLError
from urllib.request import Request, urlopen

from sf_harness.market_index import (
    CURRENT_RELEASE_SQL,
    connect,
    latest_market,
    latest_oracle_context,
    latest_own_results,
)
from sf_harness.oracle_core import (
    COMPONENTS,
    DEFAULT_LIVE_CAP_MW,
    decompose_fundamentals,
)

if __package__:
    from .market import DEPLOYED_STRATEGIES, _canonical_hour_iso
else:
    from market import DEPLOYED_STRATEGIES, _canonical_hour_iso

DEFAULT_SCREEN_URL = "https://hackathon.ana.secfo.dev/screen/data"
# Round 2 of the game: first 60 MW delivery day (leaderboard round 212).
ROUND2_START = date(2025, 7, 31)


def round2_start_day(all_days: list[str]) -> str | None:
    """First leaderboard delivery day of Round 2, or None if it is not in the data."""
    for day_str in all_days:
        if date.fromisoformat(day_str) >= ROUND2_START:
            return day_str
    return None
DEFAULT_TEAM_NAME = "bahnaci.cz"
SCREEN_CACHE_TTL_SEC = 20.0
SCREEN_TIMEOUT_SEC = 8.0

COMPONENT_LABELS: dict[str, str] = {
    "wind": "Vítr",
    "solar": "Solár",
    "load": "Spotřeba",
    "thermal": "Termika",
    "residual": "Reziduál / tok",
}

# Historical hourly bias directions (research/crowd.md): buy 06-16 UTC, sell 20-23 UTC
HOURLY_BIAS_BUY = set(range(6, 17))
HOURLY_BIAS_SELL = set(range(20, 24))


class _ScreenCache:
    def __init__(self) -> None:
        self._lock = Lock()
        self._data: dict[str, Any] | None = None
        self._fetched_at: float = 0.0
        self._fetched_iso: str | None = None

    def get(self, url: str) -> tuple[dict[str, Any], str, bool, str | None]:
        now = time.monotonic()
        with self._lock:
            if self._data is not None and (now - self._fetched_at) < SCREEN_CACHE_TTL_SEC:
                return self._data, self._fetched_iso or _now_iso(), False, None

        req = Request(url, headers={"User-Agent": "strategy-lab/1", "Accept": "application/json"})
        try:
            with urlopen(req, timeout=SCREEN_TIMEOUT_SEC) as response:
                payload = json.loads(response.read().decode("utf-8"))
            if not isinstance(payload, dict) or "pnl" not in payload:
                raise ValueError("Neplatná struktura /screen/data")
            iso = _now_iso()
            with self._lock:
                self._data = payload
                self._fetched_at = time.monotonic()
                self._fetched_iso = iso
            return payload, iso, False, None
        except (URLError, TimeoutError, OSError, ValueError) as error:
            with self._lock:
                if self._data is not None:
                    return (
                        self._data,
                        self._fetched_iso or _now_iso(),
                        True,
                        f"Použita poslední uložená data žebříčku ({error}).",
                    )
            raise RuntimeError(f"Nepodařilo se načíst veřejný žebříček ({error}).") from error


_SCREEN_CACHE = _ScreenCache()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _fmt_num(value: float, *, signed: bool = False) -> str:
    spec = "+,.0f" if signed else ",.0f"
    return format(value, spec).replace(",", " ").replace("-", "−")


def _screen_url() -> str:
    return os.environ.get("SF_SCREEN_URL") or DEFAULT_SCREEN_URL


def _pearson(xs: list[float], ys: list[float]) -> float | None:
    n = len(xs)
    if n < 3 or n != len(ys):
        return None
    mx = sum(xs) / n
    my = sum(ys) / n
    vx = sum((x - mx) ** 2 for x in xs)
    vy = sum((y - my) ** 2 for y in ys)
    if vx <= 1e-12 or vy <= 1e-12:
        return None
    cov = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    return cov / math.sqrt(vx * vy)


def _load_live_market_by_day(market_db: Path, days: list[str]) -> dict[str, dict[str, Any]]:
    """Read hourly spreads, own fills, caps, strategy label, and fundamentals for `days`."""
    if not days or not market_db.is_file():
        return {}
    start = date.fromisoformat(min(days))
    stop = date.fromisoformat(max(days)) + timedelta(days=1)

    with connect(market_db) as db:
        db.execute("BEGIN")
        game = db.execute("SELECT game_id FROM releases ORDER BY id DESC LIMIT 1").fetchone()
        if game is None:
            return {}
        game_id = game["game_id"]
        releases = {
            row["delivery_day"]: dict(row)
            for row in db.execute(
                f"SELECT r.delivery_day, r.source_round_id, r.complete, r.first_seen_utc {CURRENT_RELEASE_SQL}"
                " WHERE r.available AND r.voided_by IS NULL AND r.source_round_id IS NOT NULL",
                (game_id, start.isoformat(), stop.isoformat()),
            )
        }
        market_rows = latest_market(db, game_id, start, stop)
        own = latest_own_results(db, game_id, start, stop)
        oracle_ctx = latest_oracle_context(db, game_id, start, stop)

    by_day_rows: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in market_rows:
        ts = _canonical_hour_iso(row["delivery_utc"])
        if not ts:
            continue
        day_str = ts[:10]
        raw_ts = row["delivery_utc"]
        own_row = own.get(raw_ts) or own.get(ts) or {}
        realised_ok = bool(row["realised_available"])
        spread = row["spread_eur_mwh"] if realised_ok else None
        outlook_row = oracle_ctx["outlook"].get(raw_ts) or oracle_ctx["outlook"].get(ts)
        realised_row = oracle_ctx["realised"].get(raw_ts) or oracle_ctx["realised"].get(ts)
        comps = decompose_fundamentals(spread, outlook_row, realised_row) if spread is not None else None

        by_day_rows[day_str].append(
            {
                "delivery_utc": ts,
                "hour_utc": int(ts[11:13]),
                "realised_available": realised_ok,
                "day_ahead_price_eur_mwh": row["day_ahead_price_eur_mwh"],
                "realised_price_eur_mwh": row["realised_price_eur_mwh"] if realised_ok else None,
                "spread_eur_mwh": spread,
                "day_ahead_volume_mw": row["day_ahead_volume_mw"],
                "our_pnl_eur": own_row.get("pnl_eur"),
                "our_net_mwh": own_row.get("net_energy_mwh"),
                "spread_components_eur_mwh": comps,
            }
        )

    out: dict[str, dict[str, Any]] = {}
    for day_str in days:
        rows = sorted(by_day_rows.get(day_str, []), key=lambda r: r["delivery_utc"])
        rel = releases.get(day_str) or {}
        cap_buy, cap_sell = oracle_ctx["caps_by_day"].get(
            day_str, (DEFAULT_LIVE_CAP_MW, DEFAULT_LIVE_CAP_MW)
        )
        out[day_str] = {
            "day": day_str,
            "complete": bool(rel.get("complete", False)),
            "strategy": DEPLOYED_STRATEGIES.get(rel.get("source_round_id") or ""),
            "cap_buy_mw": cap_buy,
            "cap_sell_mw": cap_sell,
            "cap_mw": max(cap_buy, cap_sell),
            "rows": rows,
        }
    return out


def _detect_our_team(
    screen_teams: list[dict[str, Any]],
    screen_rounds: list[dict[str, Any]],
    market_by_day: dict[str, dict[str, Any]],
) -> tuple[dict[str, Any] | None, str]:
    """Identify our team from local own_results match, env override, or default name."""
    env_name = (os.environ.get("SF_TEAM_NAME") or "").strip()
    if env_name:
        for team in screen_teams:
            if team["team_name"].lower() == env_name.lower():
                return team, "env"

    # Match own_results daily sum against screen rounds
    own_daily: dict[str, float] = {}
    for day_str, info in market_by_day.items():
        vals = [r["our_pnl_eur"] for r in info["rows"] if r["our_pnl_eur"] is not None]
        if vals:
            own_daily[day_str] = sum(vals)

    if own_daily:
        best_team = None
        best_mad = float("inf")
        best_n = 0
        for team in screen_teams:
            tid = team["team_id"]
            diffs: list[float] = []
            for rnd in screen_rounds:
                d = rnd.get("delivery_day")
                if d in own_daily and tid in (rnd.get("cash") or {}):
                    diffs.append(abs(float(rnd["cash"][tid]) - own_daily[d]))
            if diffs:
                mad = sum(diffs) / len(diffs)
                if mad < best_mad or (math.isclose(mad, best_mad) and len(diffs) > best_n):
                    best_mad = mad
                    best_n = len(diffs)
                    best_team = team
        if best_team is not None and best_mad < 25.0:
            return best_team, "own_results"

    for team in screen_teams:
        if team["team_name"].lower() == DEFAULT_TEAM_NAME.lower():
            return team, "default_name"

    return (screen_teams[0], "fallback_first") if screen_teams else (None, "none")


def _compute_day_benchmarks(day_market: dict[str, Any] | None) -> dict[str, Any]:
    """Compute reference benchmark PnLs and market regime for one delivery day."""
    if not day_market or not day_market["rows"]:
        return {
            "settled_hours": 0,
            "cap_mw": DEFAULT_LIVE_CAP_MW,
            "cap_buy_mw": DEFAULT_LIVE_CAP_MW,
            "cap_sell_mw": DEFAULT_LIVE_CAP_MW,
            "full_buy_eur": None,
            "full_sell_eur": None,
            "hourly_bias_eur": None,
            "oracle_eur": None,
            "sum_spread": None,
            "mean_spread_eur_mwh": None,
            "positive_spread_hours": 0,
            "negative_spread_hours": 0,
            "our_net_mwh": None,
            "our_gross_mwh": None,
            "our_buy_hours": 0,
            "our_sell_hours": 0,
            "our_flat_hours": 0,
            "our_fill_pct": None,
            "max_possible_mwh": None,
            "regime": "unknown",
            "regime_label": "Bez dat z lokálního indexu",
            "dominant_driver": None,
            "component_spreads_sum": None,
            "wrong_side_hours": 0,
            "wrong_side_cost_eur": 0.0,
            "underfill_cost_eur": 0.0,
        }

    cap_buy = float(day_market["cap_buy_mw"])
    cap_sell = float(day_market["cap_sell_mw"])
    cap_mw = float(day_market["cap_mw"])
    rows = day_market["rows"]
    settled = [r for r in rows if r["spread_eur_mwh"] is not None]
    if not settled:
        return {
            "settled_hours": 0,
            "cap_mw": cap_mw,
            "cap_buy_mw": cap_buy,
            "cap_sell_mw": cap_sell,
            "full_buy_eur": None,
            "full_sell_eur": None,
            "hourly_bias_eur": None,
            "oracle_eur": None,
            "sum_spread": None,
            "mean_spread_eur_mwh": None,
            "positive_spread_hours": 0,
            "negative_spread_hours": 0,
            "our_net_mwh": None,
            "our_gross_mwh": None,
            "our_buy_hours": 0,
            "our_sell_hours": 0,
            "our_flat_hours": 0,
            "our_fill_pct": None,
            "max_possible_mwh": None,
            "regime": "unknown",
            "regime_label": "Čeká na vypořádání",
            "dominant_driver": None,
            "component_spreads_sum": None,
            "wrong_side_hours": 0,
            "wrong_side_cost_eur": 0.0,
            "underfill_cost_eur": 0.0,
        }

    full_buy = 0.0
    full_sell = 0.0
    hourly_bias = 0.0
    oracle = 0.0
    sum_spread = 0.0
    pos_h = 0
    neg_h = 0
    our_net = 0.0
    our_gross = 0.0
    our_buy_h = 0
    our_sell_h = 0
    our_flat_h = 0
    has_our_mwh = False
    wrong_side_h = 0
    wrong_side_cost = 0.0
    underfill_cost = 0.0
    comp_sums: dict[str, float] = {c: 0.0 for c in COMPONENTS}
    comp_abs_sums: dict[str, float] = {c: 0.0 for c in COMPONENTS}
    has_comps = False

    for r in settled:
        s = float(r["spread_eur_mwh"])
        h = int(r["hour_utc"])
        sum_spread += s
        full_buy += cap_buy * s
        full_sell += -cap_sell * s
        if h in HOURLY_BIAS_BUY:
            hourly_bias += cap_buy * s
        elif h in HOURLY_BIAS_SELL:
            hourly_bias += -cap_sell * s
        oracle += (cap_buy * s) if s >= 0 else (-cap_sell * s)
        if s > 1e-9:
            pos_h += 1
        elif s < -1e-9:
            neg_h += 1

        comps = r.get("spread_components_eur_mwh")
        if comps:
            has_comps = True
            for c in COMPONENTS:
                val = float(comps.get(c, 0.0))
                comp_sums[c] += val
                comp_abs_sums[c] += abs(val)

        mwh = r.get("our_net_mwh")
        if mwh is not None:
            has_our_mwh = True
            q = float(mwh)
            our_net += q
            our_gross += abs(q)
            if q > 1e-6:
                our_buy_h += 1
            elif q < -1e-6:
                our_sell_h += 1
            else:
                our_flat_h += 1
            opt_pnl = (cap_buy * s) if s >= 0 else (-cap_sell * s)
            our_h_pnl = q * s
            if q * s < -1e-6:
                wrong_side_h += 1
                wrong_side_cost += opt_pnl - our_h_pnl
            else:
                underfill_cost += max(0.0, opt_pnl - our_h_pnl)

    # Regime classification
    ratio_buy = (full_buy / oracle) if oracle > 1e-6 else 0.0
    ratio_sell = (full_sell / oracle) if oracle > 1e-6 else 0.0
    if ratio_sell >= 0.80:
        regime = "one_sided_sell"
        regime_label = "Jednosměrný pokles spreadu (prodejní den)"
    elif ratio_buy >= 0.80:
        regime = "one_sided_buy"
        regime_label = "Jednosměrný růst spreadu (nákupní den)"
    else:
        regime = "mixed"
        regime_label = "Smíšený den (střídání + a − hodin)"

    dominant_driver = None
    if has_comps:
        dominant_driver = max(COMPONENTS, key=lambda c: comp_abs_sums[c])

    max_possible_mwh = cap_mw * len(settled)
    return {
        "settled_hours": len(settled),
        "cap_mw": cap_mw,
        "cap_buy_mw": cap_buy,
        "cap_sell_mw": cap_sell,
        "full_buy_eur": full_buy,
        "full_sell_eur": full_sell,
        "hourly_bias_eur": hourly_bias,
        "oracle_eur": oracle,
        "sum_spread": sum_spread,
        "mean_spread_eur_mwh": sum_spread / len(settled),
        "positive_spread_hours": pos_h,
        "negative_spread_hours": neg_h,
        "our_net_mwh": our_net if has_our_mwh else None,
        "our_gross_mwh": our_gross if has_our_mwh else None,
        "our_buy_hours": our_buy_h,
        "our_sell_hours": our_sell_h,
        "our_flat_hours": our_flat_h,
        "our_fill_pct": (100.0 * our_gross / max_possible_mwh) if (has_our_mwh and max_possible_mwh > 0) else None,
        "max_possible_mwh": max_possible_mwh,
        "regime": regime,
        "regime_label": regime_label,
        "dominant_driver": dominant_driver,
        "component_spreads_sum": comp_sums if has_comps else None,
        "wrong_side_hours": wrong_side_h,
        "wrong_side_cost_eur": wrong_side_cost,
        "underfill_cost_eur": underfill_cost,
    }


def _close(a: float | None, b: float | None, *, abs_tol: float = 20.0, rel_tol: float = 0.015) -> bool:
    if a is None or b is None:
        return False
    return abs(a - b) <= max(abs_tol, rel_tol * max(abs(a), abs(b)))


def _classify_team_day(
    pnl: float,
    our_pnl: float | None,
    bench: dict[str, Any],
    is_us: bool,
) -> tuple[str, str | None]:
    """Infer a human-readable behavior label and benchmark match for one team on one day."""
    if abs(pnl) < 0.01:
        return "Neobchodoval / 0 EUR", None
    fb = bench["full_buy_eur"]
    fs = bench["full_sell_eur"]
    hb = bench["hourly_bias_eur"]
    orc = bench["oracle_eur"]

    if not is_us and our_pnl is not None and abs(pnl - our_pnl) < 1.0:
        return "Identické s námi", "us"
    if _close(pnl, fs):
        return "Plný prodej", "full_sell"
    if _close(pnl, fb):
        return "Plný nákup", "full_buy"
    if _close(pnl, hb, abs_tol=35.0, rel_tol=0.02):
        return "Hodinový bias", "hourly_bias"
    if fs is not None and abs(fs) > 200 and _close(pnl, 0.5 * fs, abs_tol=25.0, rel_tol=0.025):
        return "Poloviční prodej", None
    if fb is not None and abs(fb) > 200 and _close(pnl, 0.5 * fb, abs_tol=25.0, rel_tol=0.025):
        return "Poloviční nákup", None

    if orc is not None and orc > 500:
        cap_pct = pnl / orc
        best_dir = max(fb or 0.0, fs or 0.0)
        if bench["regime"] == "mixed" and pnl > best_dir + 500 and cap_pct >= 0.55:
            return "Selektivní timing (blízko Oracle)", None
        if cap_pct >= 0.75:
            return "Blízko Oracle", None
        if cap_pct <= -0.50:
            return "Opačný směr trhu", None

    if bench["regime"] == "one_sided_sell":
        return ("Částečný prodej" if pnl > 0 else "Proti směru (nákup)"), None
    if bench["regime"] == "one_sided_buy":
        return ("Částečný nákup" if pnl > 0 else "Proti směru (prodej)"), None
    return "Smíšená pozice", None


def _day_clusters(cash: dict[str, float], id_to_name: dict[str, str]) -> dict[str, int]:
    """Return cluster size per team_id for exact-match PnL values on a day."""
    buckets: dict[int, list[str]] = defaultdict(list)
    for tid, val in cash.items():
        if tid not in id_to_name or abs(float(val)) < 0.01:
            continue
        buckets[round(float(val) * 2)].append(tid)  # 0.50 EUR tolerance
    sizes: dict[str, int] = {}
    for members in buckets.values():
        n = len(members)
        for tid in members:
            sizes[tid] = n
    return sizes


def _short_diff_summary(
    our_pnl: float,
    best_pnl: float,
    best_name: str,
    best_match: str | None,
    beating_count: int,
    bench: dict[str, Any],
) -> str:
    if beating_count == 0:
        return "Vyhráli jsme den (nebo dělené 1. místo)."
    gap = best_pnl - our_pnl
    driver = COMPONENT_LABELS.get(bench["dominant_driver"] or "", "")
    driver_suffix = f" (hlavní faktor: {driver})" if driver else ""
    if best_match == "full_sell":
        if bench["our_net_mwh"] is not None and bench["our_net_mwh"] < 0:
            fill = bench["our_fill_pct"]
            fill_txt = f" ({fill:.0f} % limitu)" if fill is not None else ""
            return f"Vítězové drželi plný prodej; my byli méně naložení nebo část hodin nakupovali{fill_txt}{driver_suffix}."
        return f"Vítězové šli do plného prodeje, my byli na opačné straně{driver_suffix}."
    if best_match == "full_buy":
        if bench["our_net_mwh"] is not None and bench["our_net_mwh"] > 0:
            return f"Vítězové drželi plný nákup; my byli pod limitem nebo část hodin prodávali{driver_suffix}."
        return f"Vítězové nakupovali celý den, my byli na opačné straně{driver_suffix}."
    if bench["regime"] == "mixed":
        return f"Smíšený den: {best_name} lépe přepínal směr během dne (+{_fmt_num(gap)} EUR nad nás){driver_suffix}."
    return f"{beating_count} týmů nás porazilo, nejlépe {best_name} (+{_fmt_num(gap)} EUR){driver_suffix}."


def _window_style_tag(
    *,
    is_us: bool,
    corr_us: float | None,
    corr_fb: float | None,
    full_sell_days: int,
    full_buy_days: int,
    mixed_pnl: float,
    trend_pnl: float,
    active_days: int,
    n_days: int,
) -> str:
    if is_us:
        return "Náš tým"
    if n_days > 0 and active_days < max(1, n_days // 3):
        return "Málo aktivní"
    if full_sell_days >= max(2, int(0.45 * active_days)) and (corr_fb is None or corr_fb < -0.55):
        return "Systematický short / plný prodej"
    if full_buy_days >= max(2, int(0.45 * active_days)) and (corr_fb is None or corr_fb > 0.55):
        return "Systematický long / plný nákup"
    if mixed_pnl > 0 and mixed_pnl > abs(trend_pnl) * 0.45 and (corr_fb is None or abs(corr_fb) < 0.55):
        return "Selektivní / intraday timing"
    if corr_us is not None and corr_us >= 0.85:
        return "Velmi podobný nám"
    if corr_fb is not None and corr_fb <= -0.55:
        return "Převážně prodejní"
    if corr_fb is not None and corr_fb >= 0.55:
        return "Převážně nákupní"
    return "Smíšená / fundamentální"


def teams_overview(
    market_db: Path,
    *,
    span: str = "7",
    end_day: str | None = None,
    include_daily_pnl: bool = False,
) -> dict[str, Any]:
    """Build multi-day (1/7/14/30/all) team comparison vs our team with diagnostics."""
    url = _screen_url()
    payload, fetched_at, stale, warning = _SCREEN_CACHE.get(url)
    pnl_block = payload.get("pnl") or {}
    raw_teams: list[dict[str, Any]] = pnl_block.get("teams") or []
    raw_rounds: list[dict[str, Any]] = pnl_block.get("rounds") or []
    if not raw_teams or not raw_rounds:
        raise RuntimeError("Veřejný žebříček zatím neobsahuje žádná uzavřená kola.")

    all_days = [r["delivery_day"] for r in raw_rounds]
    if include_daily_pnl and end_day is not None and end_day not in all_days:
        raise KeyError(end_day)
    # Load all live market days covering the screen rounds (needed for team detection + selected window)
    if end_day and end_day in all_days:
        end_idx = all_days.index(end_day)
    else:
        end_idx = len(all_days) - 1

    if span == "all":
        start_idx = 0
        span_label = f"Vše ({end_idx + 1} dní)"
    elif span == "r2":
        r2_day = round2_start_day(all_days)
        if r2_day is None:
            raise RuntimeError("Round 2 zatím nezačala (žádné kolo od 2025-07-31).")
        if date.fromisoformat(all_days[end_idx]) < ROUND2_START:
            end_idx = all_days.index(r2_day)
        start_idx = all_days.index(r2_day)
        span_label = f"Round 2 ({end_idx - start_idx + 1} dní)"
    else:
        count = max(1, int(span))
        start_idx = max(0, end_idx - count + 1)
        span_label = f"{count} den" if count == 1 else f"{count} dní"

    window_rounds = raw_rounds[start_idx : end_idx + 1]
    window_days = [r["delivery_day"] for r in window_rounds]

    # Also load a few recent days for team detection if window is tiny
    detect_days = sorted(set(window_days).union(all_days[-5:]))
    market_by_day = _load_live_market_by_day(market_db, detect_days)
    our_team_raw, detected_by = _detect_our_team(raw_teams, raw_rounds, market_by_day)
    if our_team_raw is None:
        raise RuntimeError("Nepodařilo se určit náš tým v žebříčku.")
    our_tid = our_team_raw["team_id"]

    id_to_team = {t["team_id"]: t for t in raw_teams}
    id_to_name = {t["team_id"]: t["team_name"] for t in raw_teams}

    # Per-day benchmarks and summaries
    day_benchmarks: dict[str, dict[str, Any]] = {}
    daily_rows: list[dict[str, Any]] = []

    team_window_pnls: dict[str, list[float]] = {t["team_id"]: [] for t in raw_teams}
    team_beat_days: dict[str, int] = defaultdict(int)
    team_pos_days: dict[str, int] = defaultdict(int)
    team_active_days: dict[str, int] = defaultdict(int)
    team_exact_us: dict[str, int] = defaultdict(int)
    team_fb_days: dict[str, int] = defaultdict(int)
    team_fs_days: dict[str, int] = defaultdict(int)
    team_near_oracle: dict[str, int] = defaultdict(int)
    team_trend_pnl: dict[str, float] = defaultdict(float)
    team_mixed_pnl: dict[str, float] = defaultdict(float)

    fb_series: list[float] = []
    fb_mask_indices: list[int] = []
    our_series: list[float] = []

    bench_totals = {"full_buy_eur": 0.0, "full_sell_eur": 0.0, "hourly_bias_eur": 0.0, "oracle_eur": 0.0}
    has_bench_days = 0
    gap_by_regime: dict[str, float] = defaultdict(float)
    gap_days_by_regime: dict[str, int] = defaultdict(int)
    gap_by_driver: dict[str, float] = defaultdict(float)
    underfill_total = 0.0
    wrong_side_total = 0.0

    for idx, rnd in enumerate(window_rounds):
        day_str = rnd["delivery_day"]
        cash = {k: float(v) for k, v in (rnd.get("cash") or {}).items()}
        bench = _compute_day_benchmarks(market_by_day.get(day_str))
        day_benchmarks[day_str] = bench

        if bench["oracle_eur"] is not None:
            has_bench_days += 1
            bench_totals["full_buy_eur"] += bench["full_buy_eur"] or 0.0
            bench_totals["full_sell_eur"] += bench["full_sell_eur"] or 0.0
            bench_totals["hourly_bias_eur"] += bench["hourly_bias_eur"] or 0.0
            bench_totals["oracle_eur"] += bench["oracle_eur"] or 0.0
            fb_series.append(float(bench["full_buy_eur"] or 0.0))
            fb_mask_indices.append(idx)
            underfill_total += bench["underfill_cost_eur"]
            wrong_side_total += bench["wrong_side_cost_eur"]

        ours = cash.get(our_tid, 0.0)
        our_series.append(ours)
        clusters = _day_clusters(cash, id_to_name)

        ranked = sorted(
            ((tid, cash.get(tid, 0.0)) for tid in id_to_team),
            key=lambda item: item[1],
            reverse=True,
        )
        our_day_rank = next((i + 1 for i, (tid, _) in enumerate(ranked) if tid == our_tid), len(ranked))
        all_vals = [v for _, v in ranked]
        median_pnl = statistics.median(all_vals) if all_vals else 0.0
        beating = [(tid, val) for tid, val in ranked if tid != our_tid and val > ours + 1.0]
        best_tid, best_val = ranked[0] if ranked else (our_tid, ours)
        best_name = id_to_name.get(best_tid, best_tid)
        best_style, best_match = _classify_team_day(best_val, ours, bench, best_tid == our_tid)

        for tid in id_to_team:
            val = cash.get(tid, 0.0)
            team_window_pnls[tid].append(val)
            if abs(val) >= 0.01:
                team_active_days[tid] += 1
            if val > 0.01:
                team_pos_days[tid] += 1
            if tid != our_tid and val > ours + 1.0:
                team_beat_days[tid] += 1
            if tid != our_tid and abs(val - ours) < 1.0 and abs(val) >= 0.01:
                team_exact_us[tid] += 1
            _, match = _classify_team_day(val, ours, bench, tid == our_tid)
            if match == "full_buy":
                team_fb_days[tid] += 1
            elif match == "full_sell":
                team_fs_days[tid] += 1
            if bench["oracle_eur"] and bench["oracle_eur"] > 500 and val >= 0.70 * bench["oracle_eur"]:
                team_near_oracle[tid] += 1
            if bench["regime"] in ("one_sided_sell", "one_sided_buy"):
                team_trend_pnl[tid] += val
            elif bench["regime"] == "mixed":
                team_mixed_pnl[tid] += val

        best_gap = max(0.0, best_val - ours)
        if best_gap > 1.0:
            gap_by_regime[bench["regime"]] += best_gap
            gap_days_by_regime[bench["regime"]] += 1
            if bench["dominant_driver"]:
                gap_by_driver[bench["dominant_driver"]] += best_gap

        daily_rows.append(
            {
                "day": day_str,
                "round_number": rnd.get("number"),
                "settled_hours": bench["settled_hours"],
                "cap_mw": bench["cap_mw"],
                "strategy": (market_by_day.get(day_str) or {}).get("strategy"),
                "our_pnl_eur": ours,
                "our_net_mwh": bench["our_net_mwh"],
                "our_gross_mwh": bench["our_gross_mwh"],
                "our_fill_pct": bench["our_fill_pct"],
                "our_day_rank": our_day_rank,
                "best_team_id": best_tid,
                "best_team_name": best_name,
                "best_pnl_eur": best_val,
                "best_gap_eur": best_val - ours,
                "best_cluster_size": clusters.get(best_tid, 1),
                "best_style": best_style,
                "best_match": best_match,
                "beating_us_count": len(beating),
                "beating_us_avg_pnl_eur": (sum(v for _, v in beating) / len(beating)) if beating else None,
                "median_pnl_eur": median_pnl,
                "full_buy_eur": bench["full_buy_eur"],
                "full_sell_eur": bench["full_sell_eur"],
                "hourly_bias_eur": bench["hourly_bias_eur"],
                "oracle_eur": bench["oracle_eur"],
                "regime": bench["regime"],
                "dominant_driver": bench["dominant_driver"],
                "diff_summary": _short_diff_summary(ours, best_val, best_name, best_match, len(beating), bench),
            }
        )
        if include_daily_pnl:
            daily_rows[-1].update(
                published_pnl_eur=cash,
                complete=bool((market_by_day.get(day_str) or {}).get("complete", False)),
                wrong_side_hours=bench["wrong_side_hours"],
                wrong_side_cost_eur=bench["wrong_side_cost_eur"] if bench["our_net_mwh"] is not None else None,
                underfill_cost_eur=bench["underfill_cost_eur"] if bench["our_net_mwh"] is not None else None,
            )

    our_window_pnl = sum(our_series)
    oracle_total = bench_totals["oracle_eur"] if has_bench_days else 0.0

    teams_table: list[dict[str, Any]] = []
    for t in raw_teams:
        tid = t["team_id"]
        vals = team_window_pnls[tid]
        w_pnl = sum(vals)
        is_us = tid == our_tid
        corr_us = 1.0 if is_us else _pearson(vals, our_series)
        corr_fb = (
            _pearson([vals[i] for i in fb_mask_indices], fb_series)
            if len(fb_mask_indices) >= 3
            else None
        )
        style_tag = _window_style_tag(
            is_us=is_us,
            corr_us=corr_us,
            corr_fb=corr_fb,
            full_sell_days=team_fs_days[tid],
            full_buy_days=team_fb_days[tid],
            mixed_pnl=team_mixed_pnl[tid],
            trend_pnl=team_trend_pnl[tid],
            active_days=team_active_days[tid],
            n_days=len(window_rounds),
        )
        teams_table.append(
            {
                "team_id": tid,
                "team_name": t["team_name"],
                "is_us": is_us,
                "overall_rank": t["rank"],
                "overall_pnl_eur": float(t["released_pnl_eur"]),
                "window_pnl_eur": w_pnl,
                "gap_vs_us_eur": w_pnl - our_window_pnl,
                "active_days": team_active_days[tid],
                "positive_days": team_pos_days[tid],
                "beat_us_days": team_beat_days[tid],
                "exact_match_us_days": team_exact_us[tid],
                "corr_with_us": corr_us,
                "corr_with_full_buy": corr_fb,
                "full_buy_days": team_fb_days[tid],
                "full_sell_days": team_fs_days[tid],
                "near_oracle_days": team_near_oracle[tid],
                "oracle_capture_pct": (100.0 * w_pnl / oracle_total) if oracle_total > 1e-6 else None,
                "pnl_on_trend_days_eur": team_trend_pnl[tid],
                "pnl_on_mixed_days_eur": team_mixed_pnl[tid],
                "style_tag": style_tag,
            }
        )

    teams_table.sort(key=lambda r: r["window_pnl_eur"], reverse=True)
    for i, row in enumerate(teams_table, start=1):
        row["window_rank"] = i

    our_window_rank = next((r["window_rank"] for r in teams_table if r["is_us"]), len(teams_table))
    best_window_team = teams_table[0]
    leader_overall = min(raw_teams, key=lambda t: t["rank"])
    beating_window_teams = [r for r in teams_table if not r["is_us"] and r["window_pnl_eur"] > our_window_pnl + 1.0]

    # Build cumulative PnL series for chart: Us + top 3 rivals in window (+ overall leader if distinct)
    selected_rivals: list[dict[str, Any]] = []
    seen_ids = {our_tid}
    for cand in teams_table:
        if cand["team_id"] not in seen_ids and len(selected_rivals) < 3:
            selected_rivals.append(cand)
            seen_ids.add(cand["team_id"])
    if leader_overall["team_id"] not in seen_ids:
        leader_row = next((r for r in teams_table if r["team_id"] == leader_overall["team_id"]), None)
        if leader_row:
            selected_rivals.append(leader_row)

    def _cum(values: list[float]) -> list[float]:
        total = 0.0
        res: list[float] = []
        for v in values:
            total += v
            res.append(round(total, 2))
        return res

    cumulative_series = {
        "days": window_days,
        "us": {
            "team_id": our_tid,
            "team_name": our_team_raw["team_name"],
            "daily": [round(v, 2) for v in our_series],
            "cumulative": _cum(our_series),
        },
        "rivals": [
            {
                "team_id": r["team_id"],
                "team_name": r["team_name"],
                "window_rank": r["window_rank"],
                "daily": [round(v, 2) for v in team_window_pnls[r["team_id"]]],
                "cumulative": _cum(team_window_pnls[r["team_id"]]),
            }
            for r in selected_rivals
        ],
        "full_sell_cumulative": _cum([float(d["full_sell_eur"] or 0.0) for d in daily_rows]) if has_bench_days else None,
        "full_buy_cumulative": _cum([float(d["full_buy_eur"] or 0.0) for d in daily_rows]) if has_bench_days else None,
    }

    # Automated window insights
    insights: list[dict[str, Any]] = []
    if beating_window_teams:
        top_rival = beating_window_teams[0]
        insights.append(
            {
                "title": f"{len(beating_window_teams)} týmů nás v tomto období porazilo",
                "detail": (
                    f"Nejlepší byl {top_rival['team_name']} ({_fmt_num(top_rival['window_pnl_eur'], signed=True)} EUR, "
                    f"+{_fmt_num(top_rival['gap_vs_us_eur'])} EUR nad námi; styl: {top_rival['style_tag'].lower()})."
                ),
                "tone": "warn",
            }
        )
    else:
        insights.append(
            {
                "title": "V tomto období jsme na 1. místě",
                "detail": f"Naše PnL {_fmt_num(our_window_pnl, signed=True)} EUR poráží všech {len(teams_table) - 1} ostatních týmů.",
                "tone": "good",
            }
        )

    if has_bench_days:
        trend_gap = gap_by_regime["one_sided_sell"] + gap_by_regime["one_sided_buy"]
        mixed_gap = gap_by_regime["mixed"]
        if trend_gap > 0 or mixed_gap > 0:
            if trend_gap >= mixed_gap:
                insights.append(
                    {
                        "title": "Největší ztráta na vítěze vzniká v jednosměrných dnech",
                        "detail": (
                            f"Součet denních mezer na 1. místo: {_fmt_num(trend_gap)} EUR v jednosměrných dnech "
                            f"({gap_days_by_regime['one_sided_sell'] + gap_days_by_regime['one_sided_buy']} dní) "
                            f"vs {_fmt_num(mixed_gap)} EUR ve smíšených dnech ({gap_days_by_regime['mixed']} dní). "
                            f"Čistý benchmark plný prodej = {_fmt_num(bench_totals['full_sell_eur'], signed=True)} EUR, "
                            f"plný nákup = {_fmt_num(bench_totals['full_buy_eur'], signed=True)} EUR."
                        ),
                        "tone": "info",
                    }
                )
            else:
                insights.append(
                    {
                        "title": "Největší ztráta na vítěze vzniká ve smíšených dnech",
                        "detail": (
                            f"Ve smíšených dnech ({gap_days_by_regime['mixed']} dní) činí součet mezer {_fmt_num(mixed_gap)} EUR "
                            f"vs {_fmt_num(trend_gap)} EUR v jednosměrných dnech — soupeři lépe přepínají nákup/prodej během dne."
                        ),
                        "tone": "info",
                    }
                )

        if wrong_side_total > 100 or underfill_total > 100:
            insights.append(
                {
                    "title": "Rozklad nevyužitého potenciálu oproti Oracle",
                    "detail": (
                        f"Špatný směr (opačná strana než spread) nás stál {_fmt_num(wrong_side_total)} EUR, "
                        f"nedoplněný limit / ploché hodiny na správné straně {_fmt_num(underfill_total)} EUR."
                    ),
                    "tone": "bad" if wrong_side_total > underfill_total else "warn",
                }
            )

        if gap_by_driver:
            top_driver = max(gap_by_driver, key=lambda k: gap_by_driver[k])
            insights.append(
                {
                    "title": f"Dominantní fundament ve dnech, kdy nás soupeři porazili: {COMPONENT_LABELS.get(top_driver, top_driver)}",
                    "detail": (
                        f"Dny, kde byl hlavní složkou spreadu {COMPONENT_LABELS.get(top_driver, top_driver).lower()}, "
                        f"tvoří {_fmt_num(gap_by_driver[top_driver])} EUR ze součtu denních mezer na vítěze dne."
                    ),
                    "tone": "info",
                }
            )

    return {
        "fetched_at_utc": fetched_at,
        "source_url": url,
        "stale": stale,
        "warning": warning,
        "has_live_index": has_bench_days > 0,
        "our_team": {
            "team_id": our_tid,
            "team_name": our_team_raw["team_name"],
            "overall_rank": our_team_raw["rank"],
            "overall_pnl_eur": float(our_team_raw["released_pnl_eur"]),
            "detected_by": detected_by,
        },
        "available_days": all_days,
        "window": {
            "start": window_days[0],
            "end": window_days[-1],
            "days_count": len(window_days),
            "span": span,
            "span_label": span_label,
        },
        "summary": {
            "our_pnl_eur": our_window_pnl,
            "our_window_rank": our_window_rank,
            "total_teams": len(teams_table),
            "best_team_name": best_window_team["team_name"],
            "best_team_pnl_eur": best_window_team["window_pnl_eur"],
            "best_gap_eur": best_window_team["window_pnl_eur"] - our_window_pnl,
            "leader_overall_name": leader_overall["team_name"],
            "leader_overall_pnl_eur": float(leader_overall["released_pnl_eur"]),
            "median_team_pnl_eur": statistics.median([r["window_pnl_eur"] for r in teams_table]),
            "beating_us_teams_count": len(beating_window_teams),
            "days_we_won": sum(1 for d in daily_rows if d["beating_us_count"] == 0),
            "days_beaten_by_any": sum(1 for d in daily_rows if d["beating_us_count"] > 0),
            "days_positive_us": sum(1 for v in our_series if v > 0),
            "benchmarks": bench_totals if has_bench_days else None,
            "insights": insights,
            **({
                "leader_gap_by_regime": [
                    {"regime": regime, "days": gap_days_by_regime[regime], "gap_eur": gap}
                    for regime, gap in sorted(gap_by_regime.items())
                ],
                "leader_gap_by_driver_eur": dict(gap_by_driver),
            } if include_daily_pnl else {}),
        },
        "teams": teams_table,
        "daily": daily_rows,
        "cumulative_series": cumulative_series,
    }


def teams_day_detail(market_db: Path, day: str | None = None) -> dict[str, Any]:
    """Build deep per-day diagnosis comparing us against all teams that beat us."""
    url = _screen_url()
    payload, fetched_at, stale, warning = _SCREEN_CACHE.get(url)
    pnl_block = payload.get("pnl") or {}
    raw_teams: list[dict[str, Any]] = pnl_block.get("teams") or []
    raw_rounds: list[dict[str, Any]] = pnl_block.get("rounds") or []
    if not raw_teams or not raw_rounds:
        raise RuntimeError("Veřejný žebříček zatím neobsahuje žádná uzavřená kola.")

    all_days = [r["delivery_day"] for r in raw_rounds]
    if day is None:
        rnd = raw_rounds[-1]
    else:
        rnd = next((r for r in raw_rounds if r["delivery_day"] == day), None)
        if rnd is None:
            raise KeyError(f"Den {day} není v žebříčku dostupný.")

    target_day = rnd["delivery_day"]
    detect_days = sorted(set([target_day]).union(all_days[-5:]))
    market_by_day = _load_live_market_by_day(market_db, detect_days)
    our_team_raw, detected_by = _detect_our_team(raw_teams, raw_rounds, market_by_day)
    if our_team_raw is None:
        raise RuntimeError("Nepodařilo se určit náš tým v žebříčku.")
    our_tid = our_team_raw["team_id"]

    day_market = market_by_day.get(target_day)
    bench = _compute_day_benchmarks(day_market)
    cash = {k: float(v) for k, v in (rnd.get("cash") or {}).items()}
    ours = cash.get(our_tid, 0.0)
    id_to_name = {t["team_id"]: t["team_name"] for t in raw_teams}
    clusters_size = _day_clusters(cash, id_to_name)

    # Exact-match clusters list
    cluster_buckets: dict[int, list[tuple[str, float]]] = defaultdict(list)
    for t in raw_teams:
        tid = t["team_id"]
        val = cash.get(tid, 0.0)
        if abs(val) >= 0.01:
            cluster_buckets[round(val * 2)].append((t["team_name"], val))
    clusters = [
        {
            "pnl_eur": members[0][1],
            "count": len(members),
            "teams": sorted(name for name, _ in members),
            "style": _classify_team_day(members[0][1], ours, bench, False)[0],
        }
        for members in cluster_buckets.values()
        if len(members) >= 2
    ]
    clusters.sort(key=lambda c: c["pnl_eur"], reverse=True)

    sum_spread = bench["sum_spread"]
    teams_rows: list[dict[str, Any]] = []
    for t in raw_teams:
        tid = t["team_id"]
        val = cash.get(tid, 0.0)
        is_us = tid == our_tid
        style, match = _classify_team_day(val, ours, bench, is_us)
        implied_mw = (
            (val / sum_spread)
            if (sum_spread is not None and abs(sum_spread) > 25.0 and bench["regime"] in ("one_sided_sell", "one_sided_buy"))
            else None
        )
        teams_rows.append(
            {
                "team_id": tid,
                "team_name": t["team_name"],
                "is_us": is_us,
                "overall_rank": t["rank"],
                "pnl_eur": val,
                "gap_vs_us_eur": val - ours,
                "oracle_capture_pct": (100.0 * val / bench["oracle_eur"]) if (bench["oracle_eur"] and bench["oracle_eur"] > 1e-6) else None,
                "inferred_style": style,
                "matches_benchmark": match,
                "cluster_size": clusters_size.get(tid, 1),
                "implied_avg_mw": implied_mw,
            }
        )
    teams_rows.sort(key=lambda r: r["pnl_eur"], reverse=True)
    for i, row in enumerate(teams_rows, start=1):
        row["day_rank"] = i

    our_day_row = next(r for r in teams_rows if r["is_us"])
    beating = [r for r in teams_rows if not r["is_us"] and r["pnl_eur"] > ours + 1.0]
    best_row = teams_rows[0]

    # Choose best winner proxy for hourly diff calculation
    if best_row["matches_benchmark"] == "full_sell":
        winner_proxy = "full_sell"
        winner_proxy_label = "Plný prodej (vítězný vzorec)"
    elif best_row["matches_benchmark"] == "full_buy":
        winner_proxy = "full_buy"
        winner_proxy_label = "Plný nákup (vítězný vzorec)"
    else:
        winner_proxy = "oracle"
        winner_proxy_label = "Oracle (správná strana každou hodinu)"

    hours_out: list[dict[str, Any]] = []
    cap_buy = float(bench["cap_buy_mw"])
    cap_sell = float(bench["cap_sell_mw"])
    wrong_hours_list: list[str] = []
    underfill_hours_list: list[str] = []
    driver_missed: dict[str, float] = defaultdict(float)

    for r in (day_market or {}).get("rows", []):
        s = r["spread_eur_mwh"]
        q = r["our_net_mwh"]
        our_h_pnl = r["our_pnl_eur"]
        comps = r["spread_components_eur_mwh"]
        dom = max(COMPONENTS, key=lambda c: abs(comps[c])) if comps else None

        if s is not None:
            fb_h = cap_buy * s
            fs_h = -cap_sell * s
            orc_h = fb_h if s >= 0 else fs_h
            proxy_h = fs_h if winner_proxy == "full_sell" else (fb_h if winner_proxy == "full_buy" else orc_h)
            actual_pnl = our_h_pnl if our_h_pnl is not None else ((q * s) if q is not None else None)
            missed_orc = (orc_h - actual_pnl) if actual_pnl is not None else None
            missed_proxy = (proxy_h - actual_pnl) if actual_pnl is not None else None

            if q is None:
                status = "pending"
            elif abs(q) < 1e-6:
                status = "flat"
                if (missed_proxy or 0.0) > 20.0:
                    underfill_hours_list.append(f"{r['hour_utc']:02d}:00")
            elif q * s < -1e-6:
                status = "wrong_side"
                wrong_hours_list.append(f"{r['hour_utc']:02d}:00")
            else:
                target_cap = cap_buy if s >= 0 else cap_sell
                if abs(q) >= target_cap - 0.5:
                    status = "hit_full"
                else:
                    status = "hit_partial"
                    if (missed_proxy or 0.0) > 20.0:
                        underfill_hours_list.append(f"{r['hour_utc']:02d}:00")

            if dom and missed_proxy is not None and missed_proxy > 0:
                driver_missed[dom] += missed_proxy
        else:
            fb_h = fs_h = orc_h = proxy_h = missed_orc = missed_proxy = None
            status = "pending"

        hours_out.append(
            {
                "delivery_utc": r["delivery_utc"],
                "hour_utc": r["hour_utc"],
                "day_ahead_price_eur_mwh": r["day_ahead_price_eur_mwh"],
                "realised_price_eur_mwh": r["realised_price_eur_mwh"],
                "spread_eur_mwh": s,
                "our_net_mwh": q,
                "our_pnl_eur": our_h_pnl,
                "full_buy_pnl_eur": fb_h,
                "full_sell_pnl_eur": fs_h,
                "oracle_pnl_eur": orc_h,
                "winner_proxy_pnl_eur": proxy_h,
                "missed_vs_oracle_eur": missed_orc,
                "missed_vs_winner_proxy_eur": missed_proxy,
                "status": status,
                "dominant_driver": dom,
                "spread_components_eur_mwh": comps,
            }
        )

    # Structured diagnosis cards
    diagnosis: list[dict[str, Any]] = []
    if not beating:
        diagnosis.append(
            {
                "title": "Tento den nás nikdo neporazil",
                "detail": (
                    f"Skončili jsme #{our_day_row['day_rank']} s {_fmt_num(ours, signed=True)} EUR"
                    + (f" (stejné PnL mělo celkem {our_day_row['cluster_size']} týmů)." if our_day_row["cluster_size"] > 1 else ".")
                ),
                "impact_eur": 0.0,
                "tone": "good",
            }
        )
    else:
        gap = best_row["pnl_eur"] - ours
        if best_row["matches_benchmark"] == "full_sell":
            diagnosis.append(
                {
                    "title": f"Vítězové ({best_row['team_name']}" + (f" a dalších {best_row['cluster_size'] - 1}" if best_row['cluster_size'] > 1 else "") + ") drželi plný prodej",
                    "detail": (
                        f"Plný prodej {bench['cap_sell_mw']:.0f} MW ve všech {bench['settled_hours']} vypořádaných hodinách dal "
                        f"{_fmt_num(bench['full_sell_eur'], signed=True)} EUR. Naše čistá pozice byla {_fmt_num(bench['our_net_mwh'], signed=True)} MWh "
                        f"z možných −{_fmt_num(bench['cap_sell_mw'] * bench['settled_hours'])} MWh."
                        if bench["our_net_mwh"] is not None
                        else f"Plný prodej dal {_fmt_num(bench['full_sell_eur'], signed=True)} EUR oproti našim {_fmt_num(ours, signed=True)} EUR."
                    ),
                    "impact_eur": gap,
                    "tone": "bad" if gap > 5000 else "warn",
                }
            )
        elif best_row["matches_benchmark"] == "full_buy":
            diagnosis.append(
                {
                    "title": f"Vítězové ({best_row['team_name']}" + (f" a dalších {best_row['cluster_size'] - 1}" if best_row['cluster_size'] > 1 else "") + ") drželi plný nákup",
                    "detail": (
                        f"Plný nákup {bench['cap_buy_mw']:.0f} MW ve všech {bench['settled_hours']} hodinách dal "
                        f"{_fmt_num(bench['full_buy_eur'], signed=True)} EUR. My měli čistou pozici {_fmt_num(bench['our_net_mwh'], signed=True)} MWh."
                        if bench["our_net_mwh"] is not None
                        else f"Plný nákup dal {_fmt_num(bench['full_buy_eur'], signed=True)} EUR oproti našim {_fmt_num(ours, signed=True)} EUR."
                    ),
                    "impact_eur": gap,
                    "tone": "bad" if gap > 5000 else "warn",
                }
            )
        elif bench["regime"] == "mixed":
            diagnosis.append(
                {
                    "title": f"Smíšený den — {best_row['team_name']} lépe trefil jednotlivé hodiny",
                    "detail": (
                        f"Den měl {bench['positive_spread_hours']} kladných a {bench['negative_spread_hours']} záporných hodin. "
                        f"{best_row['team_name']} vydělal {_fmt_num(best_row['pnl_eur'], signed=True)} EUR "
                        f"({best_row['oracle_capture_pct']:.0f} % stropu Oracle), zatímco plný nákup dal {_fmt_num(bench['full_buy_eur'], signed=True)} EUR "
                        f"a plný prodej {_fmt_num(bench['full_sell_eur'], signed=True)} EUR."
                        if best_row["oracle_capture_pct"] is not None
                        else f"{best_row['team_name']} vydělal {_fmt_num(best_row['pnl_eur'], signed=True)} EUR vs naše {_fmt_num(ours, signed=True)} EUR."
                    ),
                    "impact_eur": gap,
                    "tone": "warn",
                }
            )
        else:
            diagnosis.append(
                {
                    "title": f"{len(beating)} týmů nás porazilo (nejlépe {best_row['team_name']})",
                    "detail": f"Rozdíl na 1. místo dne: +{_fmt_num(gap)} EUR ({best_row['inferred_style']}).",
                    "impact_eur": gap,
                    "tone": "warn",
                }
            )

    if bench["wrong_side_hours"] > 0:
        diagnosis.append(
            {
                "title": f"Opačný směr v {bench['wrong_side_hours']} hodinách",
                "detail": (
                    f"Hodiny proti realizovanému spreadu ({', '.join(wrong_hours_list[:8])}"
                    f"{'…' if len(wrong_hours_list) > 8 else ''}) nás oproti Oracle stály "
                    f"{_fmt_num(bench['wrong_side_cost_eur'])} EUR."
                ),
                "impact_eur": bench["wrong_side_cost_eur"],
                "tone": "bad",
            }
        )

    if bench["underfill_cost_eur"] > 100.0:
        diagnosis.append(
            {
                "title": "Nevyužitý limit / ploché hodiny na správné straně",
                "detail": (
                    f"Na správné straně nebo při nulové pozici zůstalo ležet {_fmt_num(bench['underfill_cost_eur'])} EUR"
                    + (f" (hlavně {', '.join(underfill_hours_list[:8])}{'…' if len(underfill_hours_list) > 8 else ''})." if underfill_hours_list else ".")
                ),
                "impact_eur": bench["underfill_cost_eur"],
                "tone": "warn",
            }
        )

    if driver_missed:
        top_drv = max(driver_missed, key=lambda k: driver_missed[k])
        diagnosis.append(
            {
                "title": f"Hlavní fundamentální zdroj rozdílu: {COMPONENT_LABELS.get(top_drv, top_drv)}",
                "detail": (
                    f"V hodinách, kde jsme ztráceli na {winner_proxy_label.lower()}, připadlo "
                    f"{_fmt_num(driver_missed[top_drv])} EUR na hodiny tažené složkou {COMPONENT_LABELS.get(top_drv, top_drv).lower()}."
                ),
                "impact_eur": driver_missed[top_drv],
                "tone": "info",
            }
        )

    return {
        "fetched_at_utc": fetched_at,
        "stale": stale,
        "warning": warning,
        "day": target_day,
        "round_number": rnd.get("number"),
        "available_days": all_days,
        "strategy": (day_market or {}).get("strategy"),
        "complete": bool((day_market or {}).get("complete", False)),
        "settled_hours": bench["settled_hours"],
        "cap_mw": bench["cap_mw"],
        "regime": bench["regime"],
        "regime_label": bench["regime_label"],
        "winner_proxy": winner_proxy,
        "winner_proxy_label": winner_proxy_label,
        "our_team": {
            "team_id": our_tid,
            "team_name": our_team_raw["team_name"],
            "detected_by": detected_by,
            "pnl_eur": ours,
            "day_rank": our_day_row["day_rank"],
            "overall_rank": our_team_raw["rank"],
            "net_mwh": bench["our_net_mwh"],
            "gross_mwh": bench["our_gross_mwh"],
            "buy_hours": bench["our_buy_hours"],
            "sell_hours": bench["our_sell_hours"],
            "flat_hours": bench["our_flat_hours"],
            "max_possible_mwh": bench["max_possible_mwh"],
            "fill_pct": bench["our_fill_pct"],
        },
        "benchmarks": {
            "full_buy_eur": bench["full_buy_eur"],
            "full_sell_eur": bench["full_sell_eur"],
            "hourly_bias_eur": bench["hourly_bias_eur"],
            "oracle_eur": bench["oracle_eur"],
            "mean_spread_eur_mwh": bench["mean_spread_eur_mwh"],
            "positive_spread_hours": bench["positive_spread_hours"],
            "negative_spread_hours": bench["negative_spread_hours"],
            "best_team_name": best_row["team_name"],
            "best_team_pnl_eur": best_row["pnl_eur"],
            "beating_us_count": len(beating),
            "beating_us_avg_pnl_eur": (sum(r["pnl_eur"] for r in beating) / len(beating)) if beating else None,
        },
        "diagnosis": diagnosis,
        "clusters": clusters,
        "teams": teams_rows,
        "hours": hours_out,
    }
