"""Read-only live check of v2 against its backtest: prints a VERDICT (OK / WATCH / ROLLBACK).

  uv run python research/scripts/live_monitor/check.py            # human-readable
  uv run python research/scripts/live_monitor/check.py --json     # one JSON line

Reads runs/live/{pnl,bot,leaderboard}.jsonl and research/scripts/live_monitor/ref.json (build_ref.py). Never calls the
API, never touches the bot. The rule is described in research/live_monitor.md.
"""
from __future__ import annotations

import argparse
import json
import math
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
LIVE = ROOT / "runs" / "live"
REF = Path(__file__).resolve().parent / "ref.json"
# Exposure regimes by submission time (UTC): 00:00 CET -> 60 MW, 04:00 CET -> 180 MW.
REGIMES = (("2026-11-28T23:00:00+00:00", 60), ("2026-11-29T03:00:00+00:00", 180))
ERR_WIN, ERR_ROLLBACK = 5, 3  # >= 3 of the last 5 v2 submissions with an error or an empty book
FALLBACK_ORDERS = 6  # a v2 book this small looks like the v1/v0 fallback
STALL_S = 180  # no submission for 3 min (60 s rounds; 30/20 s later) = bot stalled, not a strategy question


def rows(name: str) -> list[dict]:
    p = LIVE / name
    out = []
    for line in p.read_text().splitlines() if p.exists() else []:
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            pass
    return out


def limit_at(utc: str) -> int:
    lim = 20
    for start, mw in REGIMES:
        if datetime.fromisoformat(utc) >= datetime.fromisoformat(start):
            lim = mw
    return lim


def evaluate(pnl: list[dict], bot: list[dict], board: list[dict], ref: dict, now: datetime) -> dict:
    lims = ref["limits"]
    win, min_rounds = ref["win"], ref["min_rounds"]
    by_strat: dict[str, float] = {}
    for r in pnl:
        by_strat[r["strategy"]] = by_strat.get(r["strategy"], 0.0) + r["pnl_eur"]
    v2 = [r for r in pnl if r["strategy"] == "v2" and not r.get("voided_by")]
    for r in v2:
        r["_lim"] = limit_at(r["submitted_utc"])
        r["_ref"] = lims.get(str(r["_lim"])) or lims["20"]
    last = v2[-win:]
    dev = sum(r["pnl_eur"] - r["_ref"]["v2_mu"] for r in last)
    var = sum(r["_ref"]["v2_sd"] ** 2 for r in last)
    z = dev / math.sqrt(var) if var else float("nan")
    v0_exp = sum(r["_ref"]["v0_mu"] for r in last)
    win_pnl = sum(r["pnl_eur"] for r in last)
    cum_dev = sum(r["pnl_eur"] - r["_ref"]["v2_mu"] for r in v2)
    cum_var = sum(r["_ref"]["v2_sd"] ** 2 for r in v2)
    z_cum = cum_dev / math.sqrt(cum_var) if cum_var else float("nan")
    ref_now = (v2[-1]["_ref"] if v2 else lims["20"])
    zc = ref_now["z_crit"]

    hours = [h for r in last for h in r.get("hours", []) if abs(h.get("filled") or 0) > 1e-9]
    hit = sum(h["pnl"] > 0 for h in hours) / len(hours) if hours else float("nan")
    ordered = sum(abs(h.get("mw") or 0) for r in last for h in r.get("hours", []))
    filled = sum(abs(h.get("filled") or 0) for r in last for h in r.get("hours", []))
    fill = filled / ordered if ordered else float("nan")
    win_days = sum(r["pnl_eur"] > 0 for r in last) / len(last) if last else float("nan")

    swap = min((r["submitted_utc"] for r in v2), default=None)
    subs = [r for r in bot if r.get("revision") is not None and not r.get("dry_run")]
    v2_subs = [r for r in subs if swap and r["utc"] >= swap][-ERR_WIN:]
    bad = [r for r in v2_subs if r.get("error") or not r.get("n_orders")]
    small = [r for r in v2_subs if 0 < (r.get("n_orders") or 0) < FALLBACK_ORDERS]
    errs_total = sum(bool(r.get("error")) for r in bot)
    last_sub = max((r["utc"] for r in bot), default=None)
    stall = (now - datetime.fromisoformat(last_sub)).total_seconds() if last_sub else float("inf")
    lb = board[-1] if board else {}

    reasons, watch = [], []
    if len(bad) >= ERR_ROLLBACK:
        reasons.append(f"{len(bad)}/{len(v2_subs)} posledních v2 odeslání s chybou/prázdnou knihou")
    if len(last) >= min_rounds and z < zc and win_pnl / len(last) < v2_mean_v0(last):
        reasons.append(f"z{len(last)}={z:.2f} < {zc} a průměr okna {win_pnl / len(last):.0f} < v0 {v2_mean_v0(last):.0f} EUR/kolo")
    if bad and len(bad) < ERR_ROLLBACK:
        watch.append(f"{len(bad)} odeslání s chybou/prázdnou knihou")
    if small:
        watch.append(f"{len(small)} v2 knih < {FALLBACK_ORDERS} orderů (fallback?)")
    if len(last) >= min_rounds and z < ref_now["watch_z"] and not reasons:
        watch.append(f"z{len(last)}={z:.2f} < {ref_now['watch_z']}")
    if v2 and v2[-1]["pnl_eur"] < v2[-1]["_ref"]["v2_p01"]:
        watch.append(f"poslední kolo {v2[-1]['pnl_eur']:.0f} < p01 backtestu {v2[-1]['_ref']['v2_p01']:.0f}")
    if hours and len(last) >= min_rounds and fill < 0.5:
        watch.append(f"fill {fill:.2f} < 0.5")
    if stall > STALL_S:
        watch.append(f"bot {stall:.0f} s bez odeslání (stall, ne strategie)")
    verdict = "ROLLBACK" if reasons else ("WATCH" if watch else "OK")
    return {
        "utc": now.isoformat(timespec="seconds"), "verdict": verdict, "reasons": reasons, "watch": watch,
        "pnl_by_strategy": {k: round(v) for k, v in by_strat.items()}, "v2_rounds": len(v2),
        "v2_expected": round(sum(r["_ref"]["v2_mu"] for r in v2)), "z_cum": round(z_cum, 2),
        "win_rounds": len(last), "win_pnl": round(win_pnl), "win_expected": round(sum(r["_ref"]["v2_mu"] for r in last)),
        "win_v0_expected": round(v0_exp), "z_win": round(z, 2), "z_crit": zc, "limit_mw": v2[-1]["_lim"] if v2 else None,
        "hit_rate_hours": round(hit, 3), "win_days": round(win_days, 3), "fill_rate": round(fill, 3),
        "errors_total": errs_total, "errors_v2_last5": len(bad), "last_submit_age_s": round(stall),
        "rank": lb.get("rank"), "teams": lb.get("total_teams"), "score": round(lb["pnl_eur"]) if lb else None,
        "leader_gap": round(lb["top5"][0][2] - lb["pnl_eur"]) if lb.get("top5") else None, "board_as_of": lb.get("as_of"),
    }


def v2_mean_v0(last: list[dict]) -> float:
    return sum(r["_ref"]["v0_mu"] for r in last) / len(last)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    ref = json.loads(REF.read_text())
    res = evaluate(rows("pnl.jsonl"), rows("bot.jsonl"), rows("leaderboard.jsonl"), ref, datetime.now(timezone.utc))
    if a.json:
        print(json.dumps(res, ensure_ascii=False))
        return
    print(f"VERDIKT: {res['verdict']}  ({res['utc']})")
    for r in res["reasons"]:
        print(f"  ROLLBACK: {r}")
    for w in res["watch"]:
        print(f"  watch: {w}")
    print(f"PnL po strategiích: {res['pnl_by_strategy']}")
    print(f"v2: {res['v2_rounds']} kol, čekáno {res['v2_expected']}, z_cum {res['z_cum']}; okno {res['win_rounds']} kol "
          f"{res['win_pnl']} vs čekáno {res['win_expected']} (v0 by dalo {res['win_v0_expected']}), "
          f"z {res['z_win']} (práh {res['z_crit']}), limit {res['limit_mw']} MW")
    print(f"hit hodin {res['hit_rate_hours']}, ziskových kol {res['win_days']}, fill {res['fill_rate']}, "
          f"chyby celkem {res['errors_total']} (v2 posl. 5: {res['errors_v2_last5']}), poslední odeslání před "
          f"{res['last_submit_age_s']} s")
    print(f"leaderboard: rank {res['rank']}/{res['teams']}, skóre {res['score']}, ztráta na 1. {res['leader_gap']} "
          f"(as of {res['board_as_of']})")


if __name__ == "__main__":
    main()
