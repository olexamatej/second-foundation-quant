"""Unified CLI: `sf-harness {discover,eval,ablate,waterfall,diagnose,stress,leaderboard,perturb,freeze,ledger,selfcheck,live}`."""

from __future__ import annotations

import argparse
import importlib
import json
import sys
import traceback
from pathlib import Path
from typing import Any

from sf_harness.ablate import run_ablation
from sf_harness.stress import run_stress
from sf_harness.diagnose import diagnose_runs
from sf_harness.discover import run_discovery
from sf_harness.evaluator import (
    CausalityViolationError,
    EvalTimeoutError,
    HoldoutLockedError,
    SelectBudgetError,
    run_evaluation,
)
from sf_harness.freeze import freeze_run
from sf_harness.leaderboard import format_leaderboard
from sf_harness.perturb import run_perturbation_check
from sf_harness.stats import verdict_tag
from sf_harness.problems import get_problem, list_problems
from sf_harness.store import load_summary, read_ledger
from sf_harness.strategies import get_strategy, list_strategies
from sf_harness.waterfall import run_waterfall


def _parse_params(raw: str | None) -> dict[str, Any]:
    if not raw:
        return {}
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("--params must be a JSON object, e.g. '{\"alpha\": 10.0}'")
    return data


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="sf-harness",
        description="Minimalist quant/forecasting research harness.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # discover
    p_disc = sub.add_parser("discover", help="Profile train+dev data -> DISCOVERY.md + PNGs")
    p_disc.add_argument("--problem", required=True, choices=list_problems())
    p_disc.add_argument("--out-dir", type=Path, default=None)
    p_disc.add_argument("--no-plots", action="store_true", help="Skip PNG generation")

    # eval
    p_eval = sub.add_parser("eval", help="Evaluate strategy, check causality & log run")
    p_eval.add_argument("--problem", required=True, choices=list_problems())
    p_eval.add_argument(
        "--strategy",
        required=True,
        help=f"Built-in ({', '.join(list_strategies())}) or `module.path:ClassName`",
    )
    p_eval.add_argument("--zone", default="dev", choices=["dev", "select", "holdout"])
    p_eval.add_argument("--params", default=None, help="JSON dict of strategy params/flags")
    p_eval.add_argument("--baseline", default=None, help="Baseline run_id for Promote Gate")
    p_eval.add_argument("--unlock-holdout", action="store_true")
    causality = p_eval.add_mutually_exclusive_group()
    causality.add_argument("--no-causality-check", dest="check_causality", action="store_false")
    causality.add_argument("--causality-check", dest="check_causality", action="store_true")
    p_eval.set_defaults(check_causality=None)
    p_eval.add_argument("--timeout", type=int, default=600, help="Wall-clock timeout in seconds")
    p_eval.add_argument("--json", dest="as_json", action="store_true", help="Single-line JSON output")
    p_eval.add_argument("--note", default="")
    p_eval.add_argument("--runs-dir", type=Path, default=None)

    # ablate
    p_abl = sub.add_parser("ablate", help="Base + each boolean flag alone (+ all) -> gain table (dev only)")
    p_abl.add_argument("--from", dest="from_run", default=None,
                       help="Take problem/strategy/params from this run_id; implies --drop")
    p_abl.add_argument("--problem", default=None, choices=list_problems())
    p_abl.add_argument("--strategy", default=None)
    p_abl.add_argument("--params", default=None, help="JSON dict of base params")
    p_abl.add_argument("--flags", default=None, help="Comma list; default = all off flags (add) / all flags (drop)")
    p_abl.add_argument("--drop", action="store_true", help="Leave-one-out from all-on champion")
    p_abl.add_argument("--runs-dir", type=Path, default=None)

    # waterfall
    p_wf = sub.add_parser("waterfall", help="Oracle ceiling L0/L1/L1+noise/level/L2 + aspect oracles -> ranked headroom (dev only)")
    p_wf.add_argument("--from", dest="from_run", default=None, help="Take problem/strategy/params from this run_id")
    p_wf.add_argument("--problem", default=None, choices=list_problems())
    p_wf.add_argument("--strategy", default=None)
    p_wf.add_argument("--params", default=None, help="JSON dict of L0 params")
    p_wf.add_argument("--aspect", action="append", default=[], metavar="module:Class",
                      help="ORACLE = True copy of the strategy that swaps one input for the truth; repeatable")
    p_wf.add_argument("--noise-sd", type=float, default=None,
                      help="Noise sd for L1+noise and level (default: RMSE of the strategy's `signal` on dev)")
    p_wf.add_argument("--runs-dir", type=Path, default=None)

    # diagnose
    p_diag = sub.add_parser("diagnose", help="Compare two runs (regimes, hours, worst-5)")
    p_diag.add_argument("run_a", help="Baseline run_id (or unique substring)")
    p_diag.add_argument("run_b", help="Candidate run_id (or unique substring)")
    p_diag.add_argument("--runs-dir", type=Path, default=None)

    # stress
    p_doc = sub.add_parser("stress", help="Dirty-data crash test: NaN, outlier, zero features, partial day")
    p_doc.add_argument("--problem", required=True, choices=list_problems())
    p_doc.add_argument("--strategy", required=True)
    p_doc.add_argument("--params", default=None)

    # leaderboard
    p_lb = sub.add_parser("leaderboard", help="Show leaderboard grouped by (problem, zone)")
    p_lb.add_argument("--problem", default=None)
    p_lb.add_argument("--zone", default=None)
    p_lb.add_argument("--runs-dir", type=Path, default=None)

    # perturb
    p_pert = sub.add_parser("perturb", help="+-15%% parameter sensitivity test (dev only)")
    p_pert.add_argument("--problem", required=True, choices=list_problems())
    p_pert.add_argument(
        "--strategy",
        required=True,
        help=f"Built-in ({', '.join(list_strategies())}) or `module.path:ClassName`",
    )
    p_pert.add_argument("--params", default=None, help="JSON dict of nominal strategy params")
    p_pert.add_argument("--jitter", type=float, default=0.15)
    p_pert.add_argument("--runs-dir", type=Path, default=None)

    # freeze
    p_frz = sub.add_parser("freeze", help="Snapshot strategy + clean-subprocess replay parity")
    p_frz.add_argument("run_id", help="Run id to freeze into final/<run_id>/")
    p_frz.add_argument("--runs-dir", type=Path, default=None)
    p_frz.add_argument("--final-dir", type=Path, default=None)
    p_frz.add_argument("--unlock-holdout", action="store_true", help="Refit the submission on holdout rows too")

    # live
    p_live = sub.add_parser("live", help="Bid every market day; fallback when the strategy fails or runs late")
    p_live.add_argument("--problem", required=True, choices=list_problems())
    p_live.add_argument("--strategy", required=True, help="Built-in or `module.path:ClassName`")
    p_live.add_argument("--params", default=None, help="JSON dict of strategy params")
    p_live.add_argument("--fallback", default="naive", help="Strategy used when the main one fails (default naive)")
    p_live.add_argument("--exchange", default="replay", help="`replay` (dry run on dev days) or `module.path:ClassName`")
    p_live.add_argument("--deadline", type=int, default=40, help="Seconds the strategy gets per day before fallback")
    p_live.add_argument("--days", type=int, default=None, help="Replay only: number of days")

    # ledger
    p_led = sub.add_parser("ledger", help="Show recent run ledger (including crashes & timeouts)")
    p_led.add_argument("--limit", type=int, default=20)
    p_led.add_argument("--runs-dir", type=Path, default=None)

    # selfcheck
    p_sc = sub.add_parser("selfcheck", help="Run the problem adapter's known-answer self-checks")
    p_sc.add_argument("--problem", required=True, choices=list_problems())

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if args.command == "discover":
            prob = get_problem(args.problem)
            md_path = run_discovery(prob, out_dir=args.out_dir, plots=not args.no_plots)
            print(f"Discovery report written to: {md_path}")
            return 0

        if args.command == "eval":
            prob = get_problem(args.problem)
            strat = get_strategy(args.strategy)
            summary, _ = run_evaluation(
                prob,
                strat,
                strategy_spec=args.strategy,
                zone=args.zone,
                params=_parse_params(args.params),
                baseline_run_id=args.baseline,
                unlock_holdout=args.unlock_holdout,
                check_causality=args.check_causality,
                timeout_s=args.timeout,
                note=args.note,
                runs_dir=args.runs_dir,
            )

            if args.as_json:
                payload = {
                    "run_id": summary.run_id,
                    "problem": summary.problem,
                    "zone": summary.zone,
                    "strategy": summary.strategy,
                    "metric": summary.metric_name,
                    "mean": summary.mean_score,
                    "median": summary.median_score,
                    "cvar10": summary.cvar_10,
                    "risk_adj": summary.risk_adj,
                    "wall_seconds": summary.wall_seconds,
                    "causality_checked": summary.causality_checked,
                    "extra_metrics": summary.extra_metrics,
                    "select_runs_so_far": summary.select_runs_so_far,
                    "gate": summary.gate,
                }
                print(json.dumps(payload))
            else:
                sel_str = (
                    f" | select_runs={summary.select_runs_so_far}"
                    if summary.select_runs_so_far is not None
                    else ""
                )
                c_tag = " [causal-ok]" if summary.causality_checked else ""
                print(
                    f"RUN {summary.run_id} | {summary.problem} [{summary.zone}] | "
                    f"{summary.strategy} ({summary.wall_seconds:.2f}s){c_tag}{sel_str}"
                )
                print(
                    f"  {summary.metric_name}: mean={summary.mean_score:.4f} | "
                    f"median={summary.median_score:.4f} | cvar10={summary.cvar_10:.4f} | "
                    f"mean{'-' if summary.higher_is_better else '+'}{summary.risk_penalty:g}sd={summary.risk_adj:.4f} | "
                    f"n_periods={summary.n_periods}"
                )
                if summary.extra_metrics:
                    extras = " | ".join(f"{k}={v:.4f}" for k, v in summary.extra_metrics.items())
                    print(f"  extras: {extras}")
                if summary.gate is not None:
                    g = summary.gate
                    vtag = verdict_tag(g)
                    status = "n/a" if vtag == "IDENTICAL" else ("PASS" if g["passed"] else "FAIL")
                    ident = f" [{vtag}]" if vtag in ("IDENTICAL", "Δ=0 NOT IDENTICAL") else ""
                    tag = "GATE" if summary.zone == "select" else f"GATE[{summary.zone}]"
                    p_s = f"{g['dm_p']:.4g}" if g["dm_p"] > 0 else "<1e-06"
                    print(
                        f"  {tag}: {status}{ident} vs {g['baseline_run_id']} | "
                        f"raw_Δ={g['raw_delta']:+.4f} | trimmed_Δ={g['trimmed_delta']:+.4f} | "
                        f"boot_p5={g['bootstrap_p5']:+.4f} | DM(lag={g['dm_lag']}) p={p_s} | "
                        f"risk_adj_Δ={g['risk_adj_gain']:+.4f} | tail_Δ={g['paired_tail_gain']:+.4f} | "
                        f"cvar_ok={g['cvar_ok']}(info)"
                    )
                    info_only = [c for c in g["checks"] if c not in g.get("binding_checks", g["checks"])]
                    if info_only:
                        print(f"  info, not binding (adapter gate_checks): {', '.join(info_only)}")
                    verdict = {
                        "IDENTICAL": "  <- IDENTICAL: same score every period (expected for A/A or all flags off)",
                        "Δ=0 NOT IDENTICAL": "  <- Δ=0 NOT IDENTICAL: same mean, different periods; a flag leaks into the base path",
                        "WORSE": "  <- WORSE: significantly worse than baseline",
                        "NOISE": "  <- NOISE: t below required, do not chase",
                        "LIKELY WINNER'S CURSE": "  <- LIKELY WINNER'S CURSE: shrink_Δ<=0",
                    }.get(vtag, "")
                    print(
                        f"  VERDICT: t={g['t_stat']:.2f} vs req={g['z_required']:.2f} "
                        f"(deflate n={g['n_trials']}) | shrink_Δ={g['shrink_delta']:+.4f} "
                        f"(tried #{g['n_tried']}) | MDE={g['mde']:.4f}{verdict}"
                    )

            if summary.gate is not None and not summary.gate["passed"]:
                # A/A or all flags off on dev is the expected outcome, not a failure.
                return 0 if summary.zone == "dev" and summary.gate["identical"] else 3
            return 0

        if args.command == "ablate":
            flags = [f.strip() for f in args.flags.split(",")] if args.flags else None
            problem_name, strat_spec, params, drop = args.problem, args.strategy, _parse_params(args.params), args.drop
            if args.from_run:
                src_run = load_summary(args.from_run, runs_dir=args.runs_dir)
                problem_name, strat_spec = src_run["problem"], src_run["strategy_spec"]
                params, drop = {**src_run["params"], **params}, True
            if not (problem_name and strat_spec):
                raise ValueError("ablate needs --from <run_id> or --problem and --strategy")
            print(
                run_ablation(
                    get_problem(problem_name),
                    get_strategy(strat_spec),
                    base_params=params,
                    flags=flags,
                    drop=drop,
                    runs_dir=args.runs_dir,
                )
            )
            return 0

        if args.command == "waterfall":
            problem_name, strat_spec, params = args.problem, args.strategy, _parse_params(args.params)
            if args.from_run:
                src_run = load_summary(args.from_run, runs_dir=args.runs_dir)
                problem_name, strat_spec = src_run["problem"], src_run["strategy_spec"]
                params = {**src_run["params"], **params}
            if not (problem_name and strat_spec):
                raise ValueError("waterfall needs --from <run_id> or --problem and --strategy")
            print(
                run_waterfall(
                    get_problem(problem_name),
                    get_strategy(strat_spec),
                    base_params=params,
                    aspects=args.aspect,
                    noise_sd=args.noise_sd,
                    runs_dir=args.runs_dir,
                )
            )
            return 0

        if args.command == "diagnose":
            print(diagnose_runs(args.run_a, args.run_b, runs_dir=args.runs_dir))
            return 0

        if args.command == "stress":
            report, ok = run_stress(
                get_problem(args.problem), get_strategy(args.strategy), _parse_params(args.params)
            )
            print(report)
            return 0 if ok else 1

        if args.command == "leaderboard":
            print(
                format_leaderboard(
                    problem=args.problem,
                    zone=args.zone,
                    runs_dir=args.runs_dir,
                )
            )
            return 0

        if args.command == "perturb":
            prob = get_problem(args.problem)
            strat = get_strategy(args.strategy)
            print(
                run_perturbation_check(
                    prob,
                    strat,
                    base_params=_parse_params(args.params),
                    jitter=args.jitter,
                    runs_dir=args.runs_dir,
                )
            )
            return 0

        if args.command == "freeze":
            final_path = freeze_run(args.run_id, runs_dir=args.runs_dir, final_root=args.final_dir,
                                    allow_holdout=args.unlock_holdout)
            print(f"Frozen snapshot verified (parity OK): {final_path}")
            final = json.loads(final_path.read_text(encoding="utf-8"))
            if not final["source_matches_run"]:
                print("WARNING: the strategy file changed since the run (scores still match); "
                      "commit the frozen source, not the run's description of it.")
            if final["submission_refit"]:
                print(f"Submission: refit on all labelled data {final['submission_refit']} -> {final['submission']}")
                left_out = final["submission_refit"].get("holdout_rows_left_out", 0)
                if left_out:
                    print(f"NOTE: the {left_out} newest labelled rows (holdout) are not in this refit. Once "
                          "holdout is run or skipped, re-freeze with --unlock-holdout (explicit user approval).")
            elif final["submission"]:
                print(f"Submission: predicts the run's own {final['zone']} split, NOT the organisers' test file "
                      "(the adapter has no load_submission_split)")
            return 0

        if args.command == "live":
            from sf_harness.live import ReplayExchange, run_live

            prob = get_problem(args.problem)
            if args.exchange == "replay":
                exchange = ReplayExchange(prob, days=args.days)
            else:
                mod_path, cls_name = args.exchange.split(":", 1)
                exchange = getattr(importlib.import_module(mod_path), cls_name)(prob)
            run_live(exchange, args.strategy, _parse_params(args.params),
                     get_strategy(args.fallback), deadline_s=args.deadline)
            if isinstance(exchange, ReplayExchange):
                print(f"replay cum_pnl={exchange.cum_pnl:.2f}")
            return 0

        if args.command == "ledger":
            rows = read_ledger(runs_dir=args.runs_dir, limit=args.limit)
            if not rows:
                print("Ledger is empty.")
                return 0
            for r in rows:
                score_s = f"mean={r['mean_score']:.4f}" if "mean_score" in r else r.get("error", "")
                print(
                    f"{r['timestamp_utc']} | {r['status']:14s} | {r['problem']:13s} "
                    f"[{r['zone']:7s}] | {r['strategy']:12s} | {r.get('wall_seconds', 0):.2f}s | {score_s} {r.get('note', '')}"
                )
            return 0

        if args.command == "selfcheck":
            prob = get_problem(args.problem)
            if not hasattr(prob, "selfcheck"):
                print(f"Problem '{args.problem}' has no selfcheck(); add one to its adapter.", file=sys.stderr)
                return 1
            checks = prob.selfcheck()
            all_ok = True
            for name, ok, detail in checks:
                all_ok = all_ok and ok
                print(f"[{'PASS' if ok else 'FAIL'}] {name} -> {detail}")
            return 0 if all_ok else 1

    except EvalTimeoutError as exc:
        print(f"TIMEOUT: {exc}", file=sys.stderr)
        return 4
    except (HoldoutLockedError, SelectBudgetError, CausalityViolationError, FileNotFoundError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        tb = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__, limit=-4))
        print(tb, file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
