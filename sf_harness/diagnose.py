"""Diagnostic diff between two runs: stability, regimes, residuals of B, worst/best periods."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from sf_harness.problems import get_problem
from sf_harness.stats import evaluate_promote_gate
from sf_harness.store import load_artifact, load_summary


def diagnose_runs(
    run_a_id: str,
    run_b_id: str,
    runs_dir: Path | None = None,
) -> str:
    """Compare baseline run A vs candidate run B and return a concise terminal report."""
    sum_a = load_summary(run_a_id, runs_dir=runs_dir)
    sum_b = load_summary(run_b_id, runs_dir=runs_dir)

    if sum_a["problem"] != sum_b["problem"] or sum_a["zone"] != sum_b["zone"]:
        raise ValueError("Cannot diagnose runs from different problems or zones.")
    if sum_a.get("data_fingerprint") != sum_b.get("data_fingerprint"):
        raise ValueError(
            f"Data fingerprint mismatch: {sum_a.get('data_fingerprint')} != {sum_b.get('data_fingerprint')}."
        )
    if list(sum_a["period_ids"]) != list(sum_b["period_ids"]):
        raise ValueError("period_ids mismatch between runs.")

    hib = bool(sum_a["higher_is_better"])
    scores_a = np.asarray(sum_a["period_scores"], dtype=float)
    scores_b = np.asarray(sum_b["period_scores"], dtype=float)
    period_ids = list(sum_a["period_ids"])
    gain = (scores_b - scores_a) if hib else (scores_a - scores_b)

    g_b = sum_b.get("gate") or {}
    n_trials, n_tried = int(g_b.get("n_trials", 1)), int(g_b.get("n_tried", 1))
    gate = evaluate_promote_gate(
        scores_a, scores_b, hib, sum_a["run_id"], n_trials=n_trials, n_tried=n_tried,
        # the knobs the run was gated with (older summaries: the strict defaults)
        **{k: g_b[k] for k in ("risk_penalty", "alpha") if k in g_b},
        **({"binding_checks": tuple(g_b["binding_checks"])} if "binding_checks" in g_b else {}),
    )
    ident_str = " [IDENTICAL]" if gate.identical else (" [Δ=0 NOT IDENTICAL]" if gate.raw_delta == 0.0 else "")
    lines: list[str] = [
        f"=== DIAGNOSE: {sum_a['strategy']} ({sum_a['run_id']}) -> {sum_b['strategy']} ({sum_b['run_id']}){ident_str} ===",
        f"Problem: {sum_a['problem']} | Zone: {sum_a['zone']} | Metric: {sum_a['metric_name']} "
        f"({'higher' if hib else 'lower'} is better)",
        f"Mean A: {scores_a.mean():.4f} | Mean B: {scores_b.mean():.4f} | "
        f"Raw Δ(gain): {gate.raw_delta:+.4f} | Trimmed Δ: {gate.trimmed_delta:+.4f} | "
        f"BlockBoot p5: {gate.bootstrap_p5:+.4f} | DM(lag={gate.dm_lag}) p={gate.dm_p:.4g} | "
        f"Win-rate: {100.0 * np.mean(gain > 0):.1f}% | t={gate.t_stat:.2f} vs req={gate.z_required:.2f} | "
        f"shrink_Δ={gate.shrink_delta:+.4f} (tried #{n_tried}) | MDE={gate.mde:.4f}",
        f"CVaR10 A: {gate.cvar_baseline:.4f} | CVaR10 B: {gate.cvar_candidate:.4f} | "
        f"PairedTail10 Δ: {gate.paired_tail_gain:+.4f} | GATE: {'PASS' if gate.passed else 'FAIL'}",
    ]
    if len(gain) > 10:
        top5 = np.argsort(gain)[-5:]
        rest = np.delete(gain, top5)
        frag = "  <- FRAGILE: gain lives in 5 days" if rest.mean() <= 0 < gain.mean() else ""
        share = f" | top-5 = {gain[top5].sum() / gain.sum():.0%} of net gain" if gain.sum() > 0 else ""
        lines.append(f"Drop-top-5: Δ without 5 best periods = {rest.mean():+.4f}{share}{frag}")
        h1, h2 = np.array_split(gain, 2)
        unstable = "  <- UNSTABLE: sign flips over time" if (h1.mean() > 0) != (h2.mean() > 0) else ""
        lines.append(f"Half-split: Δ 1st half = {h1.mean():+.4f} (t={_t(h1):.2f}) | 2nd half = {h2.mean():+.4f} (t={_t(h2):.2f}){unstable}")

    ex_a, ex_b = sum_a.get("extra_metrics") or {}, sum_b.get("extra_metrics") or {}
    shared = [k for k in ex_a if k in ex_b]
    if shared:
        lines.append("\n--- Extra Metrics (A -> B) ---")
        for k in shared:
            lines.append(f"  {k:14s} {ex_a[k]:12.4f} -> {ex_b[k]:12.4f}  ({ex_b[k] - ex_a[k]:+.4f})")

    # Granular diagnostics from local artifacts; a teammate's run has none (artifacts are not in git).
    arts: dict[str, dict | None] = {}
    for s in (sum_a, sum_b):
        try:
            arts[s["run_id"]] = load_artifact(s["run_id"], runs_dir=runs_dir)
        except FileNotFoundError:
            arts[s["run_id"]] = None
            lines.append(f"\n(No local artifact for {s['run_id']}: re-run it on this machine for regimes.)")
    art_a, art_b = arts[sum_a["run_id"]], arts[sum_b["run_id"]]

    regimes = next((a.get("regimes") for a in (art_a, art_b) if a and a.get("regimes")), None)
    if regimes and len(regimes) == len(gain):
        lines.append("\n--- By Regime ---")
        df_reg = pd.DataFrame({"regime": regimes, "a": scores_a, "b": scores_b, "gain": gain})
        for reg, grp in df_reg.groupby("regime", sort=True):
            lines.append(
                f"  {str(reg):10s} (n={len(grp):3d}): "
                f"A={grp['a'].mean():.4f}  B={grp['b'].mean():.4f}  "
                f"gain={grp['gain'].mean():+.4f}  win={100.0 * (grp['gain'] > 0).mean():4.1f}%"
            )

    if (
        not hib  # hourly abs-error profile only makes sense when y_pred is a forecast of y_true
        and art_a
        and art_b
        and art_a.get("timestamps")
        and art_a.get("y_true") is not None
        and art_a.get("y_pred") is not None
        and art_b.get("y_pred") is not None
    ):
        ts = pd.to_datetime(art_a["timestamps"])
        y_true = np.asarray(art_a["y_true"], dtype=float)
        err_a = np.abs(y_true - np.asarray(art_a["y_pred"], dtype=float))
        err_b = np.abs(y_true - np.asarray(art_b["y_pred"], dtype=float))
        df_h = pd.DataFrame({"hour": ts.hour, "gain": err_a - err_b})
        by_hour = df_h.groupby("hour")["gain"].mean()
        lines.append("\n--- Hourly MAE Gain (B vs A) ---")
        lines.append(
            "  Best 3 hours : "
            + ", ".join(f"h{int(h):02d} ({v:+.3f})" for h, v in by_hour.nlargest(3).items())
        )
        lines.append(
            "  Worst 3 hours: "
            + ", ".join(f"h{int(h):02d} ({v:+.3f})" for h, v in by_hour.nsmallest(3).items())
        )

    if art_b and art_b.get("timestamps") and art_b.get("y_true") is not None and art_b.get("y_pred") is not None:
        lines += _residual_report(sum_b, art_b)

    order = np.argsort(gain)
    lines.append("\n--- Top 5 Worst Periods (B bled vs A) ---")
    for idx in order[:5]:
        reg = f" [{regimes[idx]}]" if regimes else ""
        lines.append(
            f"  {period_ids[idx]}{reg}: A={scores_a[idx]:.4f}  B={scores_b[idx]:.4f}  gain={gain[idx]:+.4f}"
        )

    lines.append("\n--- Top 5 Best Periods (B won vs A) ---")
    for idx in order[-5:][::-1]:
        reg = f" [{regimes[idx]}]" if regimes else ""
        lines.append(
            f"  {period_ids[idx]}{reg}: A={scores_a[idx]:.4f}  B={scores_b[idx]:.4f}  gain={gain[idx]:+.4f}"
        )

    return "\n".join(lines)


def _t(x: np.ndarray) -> float:
    sd = float(np.std(x, ddof=1)) if len(x) > 1 else 0.0
    return float(np.mean(x)) / (sd / np.sqrt(len(x))) if sd > 0 else 0.0


def _acf(r: np.ndarray, lag: int) -> float:
    if len(r) <= lag + 2:
        return float("nan")
    return float(np.corrcoef(r[:-lag], r[lag:])[0, 1])


def _residual_report(summary: dict, art: dict) -> list[str]:
    """What B's forecast misses: bias by hour/dow, leftover autocorrelation, unused feature signal."""
    ts = pd.to_datetime(art["timestamps"])
    resid = np.asarray(art["y_true"], dtype=float) - np.asarray(art["y_pred"], dtype=float)
    ok = np.isfinite(resid)
    out = ["\n--- Residuals of B (y_true − y_pred; read only if y_pred is a forecast, not a bid) ---"]
    out.append(f"  bias={np.nanmean(resid):+.3f}  MAE={np.nanmean(np.abs(resid)):.3f}  RMSE={np.sqrt(np.nanmean(resid**2)):.3f}")
    try:
        split = get_problem(summary["problem"]).load_split(summary["zone"])
    except Exception:  # teammate summaries / renamed problems: no local data
        split = None
    p = split.rows_per_period if split is not None else 24
    out.append(f"  ACF lag 1/{p}/{7 * p} (1 row / 1 period / 1 week): "
               + " / ".join(f"{_acf(resid[ok], k):+.2f}" for k in (1, p, 7 * p))
               + "   (|ACF period| or |ACF week| > 0.2 = daily/weekly structure left unmodelled)")
    df = pd.DataFrame({"r": resid, "hour": ts.hour, "dow": ts.dayofweek})
    by_h = df.groupby("hour")["r"].mean()
    by_d = df.groupby("dow")["r"].mean()
    out.append("  Bias by hour, worst 3: " + ", ".join(f"h{int(h):02d} ({v:+.2f})" for h in by_h.abs().nlargest(3).index for v in [by_h[h]]))
    out.append("  Bias by dow (Mon..Sun): " + " ".join(f"{by_d.get(d, float('nan')):+.2f}" for d in range(7)))
    try:
        if split is None:
            raise FileNotFoundError("no local split")
        feats = split.test_df[split.feature_cols].iloc[: len(resid)]
        corr = {c: float(np.corrcoef(resid[ok], feats[c].to_numpy(dtype=float)[ok])[0, 1]) for c in split.feature_cols}
        corr = {c: v for c, v in corr.items() if np.isfinite(v)}
        if corr:
            top = sorted(corr.items(), key=lambda kv: -abs(kv[1]))[:5]
            out.append("  corr(resid, feature): " + ", ".join(f"{c}={v:+.2f}" for c, v in top)
                       + "   (|corr| > 0.1 = the feature still carries signal B ignores)")
    except Exception as exc:  # feature data is optional (teammate summaries, renamed problems)
        out.append(f"  (feature correlation skipped: {type(exc).__name__})")
    return out
