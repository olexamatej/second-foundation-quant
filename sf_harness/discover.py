"""Fast dataset discovery profiler (train+dev only) -> DISCOVERY.md + optional PNGs."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from sf_harness.core import Problem, harness_home


def run_discovery(
    problem: Problem,
    out_dir: Path | None = None,
    *,
    plots: bool = True,
) -> Path:
    """Profile non-select/non-holdout data and write DISCOVERY.md (+ optional 3 PNG charts)."""
    df = problem.load_full_data(allow_holdout=False).copy()
    dest = out_dir or (harness_home() / "runs" / "discovery" / problem.name)
    dest.mkdir(parents=True, exist_ok=True)

    split = problem.load_split("dev")
    target = split.target_col
    time_col = split.time_col
    ts = pd.to_datetime(df[time_col])
    y = df[target].astype(float)

    p = int(split.rows_per_period)
    lags = [1, 2, p, 2 * p, 7 * p]
    acfs = {lag: float(y.autocorr(lag=lag)) for lag in lags if len(y) > lag}
    num_cols = [c for c in df.select_dtypes(include=[np.number]).columns if c != target]
    corrs = {c: float(df[c].corr(y)) for c in num_cols}

    q01, q05, q50, q95, q99 = np.nanpercentile(y, [1, 5, 50, 95, 99])
    neg_pct = float(100.0 * (y < 0).mean())
    spike_thr = float(q95 + 1.5 * (q95 - q50))
    spike_pct = float(100.0 * (y > spike_thr).mean())

    plot_names: list[str] = []
    if plots:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        fig, ax = plt.subplots(figsize=(10, 3.2))
        ax.plot(ts, y, linewidth=0.5, alpha=0.65, label=target)
        ax.plot(ts, y.rolling(7 * p, min_periods=p).mean(), linewidth=1.3, label="7d rolling mean")
        ax.set_title(f"{problem.name}: {target} (train + dev only)")
        ax.legend(loc="upper right")
        fig.tight_layout()
        p1 = dest / "01_series.png"
        fig.savefig(p1, dpi=120)
        plt.close(fig)

        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10, 3.2))
        tmp = pd.DataFrame({"y": y, "hour": ts.dt.hour, "dow": ts.dt.dayofweek})
        tmp.groupby("hour")["y"].mean().plot(ax=ax1, marker="o", title="Mean by Hour")
        tmp.groupby("dow")["y"].mean().plot(ax=ax2, kind="bar", title="Mean by Day-of-Week (0=Mon)")
        fig.tight_layout()
        p2 = dest / "02_seasonality.png"
        fig.savefig(p2, dpi=120)
        plt.close(fig)

        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10, 3.2))
        ax1.hist(y.dropna(), bins=60, alpha=0.8)
        ax1.axvline(q05, color="r", linestyle="--", linewidth=1)
        ax1.axvline(q95, color="r", linestyle="--", linewidth=1)
        ax1.set_title(f"{target} Distribution (5%/95% dashed)")
        ax2.bar([str(k) for k in acfs], list(acfs.values()))
        ax2.set_ylim(-0.2, 1.0)
        ax2.set_title("Target Autocorrelation (lags)")
        fig.tight_layout()
        p3 = dest / "03_dist_acf.png"
        fig.savefig(p3, dpi=120)
        plt.close(fig)
        plot_names = [p1.name, p2.name, p3.name]

    md_lines = [
        f"# Discovery Report: `{problem.name}` (Train + Dev Only; Select & Holdout Excluded)",
        "",
        f"- **Rows:** {len(df):,} | **Range:** `{ts.min()}` -> `{ts.max()}`",
        f"- **Target:** `{target}` | **Missing:** {int(y.isna().sum())}",
        f"- **Quantiles (1/5/50/95/99%):** {q01:.2f} / {q05:.2f} / {q50:.2f} / {q95:.2f} / {q99:.2f}",
        f"- **Negative values:** {neg_pct:.2f}% | **Spikes (> {spike_thr:.1f}):** {spike_pct:.2f}%",
        "",
        "## Schema & Missingness",
        "Known = in the adapter's `feature_cols` (known at gate closure). Any other column is known only "
        "for earlier periods: a high Corr(target) there is not a usable signal for the same period.",
        "",
        "| Column | Known | Dtype | Missing | Mean | Std | Corr(target) |",
        "|---|---|---|---:|---:|---:|---:|",
    ]
    known = set(split.feature_cols) | {time_col}
    for c in df.columns:
        miss = int(df[c].isna().sum())
        k = "yes" if c in known else ("target" if c == target else "past only")
        if pd.api.types.is_numeric_dtype(df[c]):
            corr_s = "1.000" if c == target else f"{corrs.get(c, float('nan')):.3f}"
            md_lines.append(
                f"| `{c}` | {k} | {df[c].dtype} | {miss} | {df[c].mean():.3f} | {df[c].std():.3f} | {corr_s} |"
            )
        else:
            md_lines.append(f"| `{c}` | {k} | {df[c].dtype} | {miss} | - | - | - |")

    md_lines += [
        "",
        "## Target Autocorrelations",
        ", ".join(f"lag {k}: **{v:.3f}**" for k, v in acfs.items()),
    ]
    if plot_names:
        md_lines += ["", "## Plots", *(f"- `{name}`" for name in plot_names)]

    md_path = dest / "DISCOVERY.md"
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    return md_path
