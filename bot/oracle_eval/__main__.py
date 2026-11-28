"""CLI entrypoint for Modular Per-Parts Oracle Evaluation (`uv run python -m bot.oracle_eval`).

Examples:
  # Full per-parts diagnostic on current live strategy (v2r) vs v2 & v3 on 180 MW phase:
  uv run python -m bot.oracle_eval --strategy bot.strategy_v2:decide bot.strategy_v2r:decide bot.strategy_v3:decide --start 2024-07-01

  # Run only specific parts (e.g. fundamentals + volatility + execution_mm):
  uv run python -m bot.oracle_eval --strategy bot.strategy_v2r:decide --parts fundamentals,volatility,execution_mm

  # Compact multi-strategy comparison + ranked lacks only:
  uv run python -m bot.oracle_eval --strategy bot.strategy_v2:decide bot.strategy_v2r:decide --compact

  # Include live VM SQLite oracle diagnostics alongside historical parts (or live-only):
  uv run python -m bot.oracle_eval --source live
  uv run python -m bot.oracle_eval --source all --strategy bot.strategy_v2r:decide --start 2024-07-01 --json-out runs/oracle_parts.json
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from bot import oracle as orc  # noqa: E402
from bot.oracle_eval.parts import ALL_PARTS, eval_live_part  # noqa: E402
from bot.oracle_eval.scorecard import (  # noqa: E402
    diagnose_lacks,
    format_parts_report,
    run_parts_eval,
    serialize_parts_result,
)


def main() -> None:
    ap = argparse.ArgumentParser(description="Modular Per-Parts Oracle Evaluator & Bottleneck Scorecard")
    ap.add_argument("--source", choices=("historical", "live", "all"), default="historical",
                    help="Run historical per-parts eval, live VM SQLite eval, or both ('all')")
    ap.add_argument("--strategy", nargs="+", default=["bot.strategy_v2r:decide"],
                    help="One or more strategies (module:fn) to compare against the Oracle")
    ap.add_argument("--parts", default=",".join(ALL_PARTS),
                    help=f"Comma-separated parts to run: {','.join(ALL_PARTS)} (default: all)")
    ap.add_argument("--limit-mw", type=float, default=180.0, help="Per-hour MW limit (20, 60, 180)")
    ap.add_argument("--max-orders", type=int, default=10, help="Max orders per side per hour (1 or 10)")
    ap.add_argument("--start", default="2023-07-01", help="Historical start date YYYY-MM-DD (UTC)")
    ap.add_argument("--end", default=None, help="Optional exclusive end date YYYY-MM-DD (UTC)")
    ap.add_argument("--market-db", type=Path, default=orc.DEFAULT_VM_MARKET_DB,
                    help="Path to live market-index SQLite DB")
    ap.add_argument("--compact", action="store_true", help="Print only strategy comparison + ranked lacks")
    ap.add_argument("--json-out", type=Path, default=None, help="Write structured per-parts JSON report")
    ap.add_argument("--export-bot-dir", type=Path, default=None,
                    help="Export each evaluated strategy's hourly JSON for Strategy Lab upload")
    args = ap.parse_args()

    if args.source == "live":
        lp = eval_live_part(args.market_db)
        findings = diagnose_lacks({"live": lp}, max(1, int(lp.summary.get("settled_hours", 24) // 24)))
        print("=" * 104)
        print(lp.title)
        print("=" * 104)
        for k, v in lp.summary.items():
            if not isinstance(v, (dict, list)):
                print(f"  {k}: {v}")
        for tname, df in lp.tables.items():
            if len(df):
                print(f"\n  [{tname}]")
                print("  " + df.to_string(index=False).replace("\n", "\n  "))
        if args.json_out:
            args.json_out.parent.mkdir(parents=True, exist_ok=True)
            args.json_out.write_text(json.dumps({
                "live": {
                    "summary": lp.summary,
                    "findings": [f.__dict__ for f in findings],
                    "tables": {k: v.to_dict(orient="records") for k, v in lp.tables.items()},
                }
            }, indent=2), encoding="utf-8")
            print(f"\nSaved live per-parts JSON to {args.json_out}")
        return

    parts_list = tuple(p.strip() for p in args.parts.split(",") if p.strip())
    unknown = [p for p in parts_list if p not in ALL_PARTS]
    if unknown:
        raise SystemExit(f"Unknown part(s): {unknown}. Valid parts: {ALL_PARTS}")

    t0 = time.perf_counter()
    mkt = orc.load_market()
    print(f"Loaded historical archive {mkt.archive.name[:12]}… ({len(mkt.prices)}h) in {time.perf_counter()-t0:.1f}s")

    res = run_parts_eval(
        args.strategy,
        parts=parts_list,
        market=mkt,
        start=args.start,
        end=args.end,
        limit_mw=args.limit_mw,
        max_orders=args.max_orders,
        include_live=(args.source == "all"),
        market_db=args.market_db,
    )
    print(format_parts_report(res, compact=args.compact))

    if args.export_bot_dir:
        args.export_bot_dir.mkdir(parents=True, exist_ok=True)
        for spec, entry in res["strategies"].items():
            slug = spec.replace(".", "_").replace(":", "_")
            out_p = args.export_bot_dir / f"{slug}.json"
            orc.export_dashboard_bot_json(entry["bot"], out_p, name=spec)
            print(f"Exported Strategy Lab bot JSON -> {out_p}")

    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(serialize_parts_result(res), indent=2), encoding="utf-8")
        print(f"Saved per-parts JSON scorecard -> {args.json_out}")


if __name__ == "__main__":
    main()
