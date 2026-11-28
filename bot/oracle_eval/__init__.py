"""Modular Per-Parts Oracle Evaluation Suite (`bot/oracle_eval`).

Evaluates any strategy against the exact Historical & Live Oracle across 7 independent
diagnostic parts, producing a ranked **Lack / Bottleneck Scorecard** so every model change
immediately shows *which part* improved and *where the model still lacks*.

Parts:
  1. `waterfall`     — Signal vs DA-price vs sizing/execution ceiling decomposition (L0 -> L1 -> L2)
  2. `fundamentals`  — Per-fundamental attribution (wind, solar, load, thermal, residual):
                       ceiling share, standalone PnL, correlation, directional hit, bias, R²
  3. `volatility`    — Spread volatility (`|spread|` Q1–Q4), 15m intra-hour vol, asymmetric tails
                       (positive vs negative spreads, extreme spikes)
  4. `time_calendar` — UTC hour blocks, weekday vs weekend, monthly drift/stability
  5. `execution_mm`  — Market making & execution: fill rate, adverse selection, limit-vs-taker edge,
                       2-sided MM capture, DA curve steepness (`k_da`), DA & realised impact
  6. `crowd`         — Multi-player crowd stress test (Gaussian noise + herding crowd flow)
  7. `live`          — Live VM SQLite (`live.sqlite3`) Oracle vs `own_results` per-part diagnosis
"""

from bot.oracle_eval.parts import (
    ALL_PARTS,
    PartResult,
    eval_crowd_part,
    eval_execution_mm_part,
    eval_fundamentals_part,
    eval_live_part,
    eval_time_calendar_part,
    eval_volatility_part,
    eval_waterfall_part,
)
from bot.oracle_eval.scorecard import (
    BottleneckFinding,
    diagnose_lacks,
    format_parts_report,
    run_parts_eval,
)

__all__ = [
    "ALL_PARTS",
    "PartResult",
    "BottleneckFinding",
    "eval_waterfall_part",
    "eval_fundamentals_part",
    "eval_volatility_part",
    "eval_time_calendar_part",
    "eval_execution_mm_part",
    "eval_crowd_part",
    "eval_live_part",
    "diagnose_lacks",
    "run_parts_eval",
    "format_parts_report",
]
