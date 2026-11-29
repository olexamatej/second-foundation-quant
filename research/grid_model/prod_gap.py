"""Explain the fixed extension's hybrid-versus-pinned gap from paired replay artifacts."""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from research.grid_model.study import _digest, _read_json, _write_json
from sf_harness.core import DatasetSplit, EvaluationOutput, compute_data_fingerprint
from sf_harness.evaluator import run_evaluation
from sf_harness.store import load_artifact, load_summary


_TIME = "__delivery_utc__"
_HOURS = 24
_IMPACT = 0.02
_MODELS = ("hybrid", "pinned", "clean")
_ROLES = (*_MODELS, "actual")
_TRACE = ("pnl_eur", "da", "settlement", "filled_mwh")
_CASH = ("delta_eur", "position_eur", "da_eur", "rt_eur")


def _paid(mwh, price):
    return np.multiply(mwh, np.asarray(price, dtype=float), out=np.zeros_like(mwh, dtype=float), where=mwh != 0)


def _aligned_artifacts(report, runs_dir):
    comparison = report["portfolio"]["scenarios"]["0.02"]
    runs = {
        "hybrid": comparison["hybrid"]["pinned_selector"]["run_id"],
        "pinned": comparison["pinned_vs_receipts"]["run_id"],
        "clean": comparison["clean_vs_receipts"]["run_id"],
        "actual": report["portfolio"]["actual_receipts"]["run_id"],
    }
    summaries = {name: load_summary(run_id, runs_dir=runs_dir) for name, run_id in runs.items()}
    periods = summaries["actual"]["period_ids"]
    if periods != sorted(set(periods)):
        raise ValueError("Expected unique, ordered paired delivery days.")
    timestamps = [f"{day}T{h:02}:00:00Z" for day in periods for h in range(_HOURS)]
    index = pd.DatetimeIndex(pd.to_datetime(timestamps, utc=True), name="delivery_utc")
    traces = pd.DataFrame(index=index)
    for role in _ROLES:
        run, artifact = summaries[role], load_artifact(runs[role], runs_dir=runs_dir)
        aligned_keys = ("problem", "zone", "data_fingerprint", "period_ids")
        if any(run[key] != summaries["actual"][key] for key in aligned_keys) or artifact["timestamps"] != timestamps:
            raise ValueError(f"Paired auction sample differs for {role}.")
        if artifact["run_id"] != runs[role] or artifact["period_ids"] != periods:
            raise ValueError(f"Artifact identity differs from canonical run for {role}.")
        expected_impact = 0.0 if role == "actual" else _IMPACT
        if run["extra_metrics"]["incremental_rt_impact_eur_mwh_per_mw"] != expected_impact:
            raise ValueError(f"Settlement impact scenario differs for {role}.")
        for column in _TRACE:
            traces[f"{role}_{column}"] = np.asarray(artifact["hourly_results"][column], dtype=float)
        daily = traces[f"{role}_pnl_eur"].to_numpy().reshape(-1, _HOURS).sum(axis=1)
        np.testing.assert_allclose(daily, run["period_scores"], rtol=0, atol=1e-7, err_msg=role)
        np.testing.assert_allclose(daily, artifact["period_scores"], rtol=0, atol=1e-7, err_msg=role)

    for role in _MODELS:
        q, da, rt = (traces[f"{role}_{name}"].to_numpy() for name in ("filled_mwh", "da", "settlement"))
        np.testing.assert_allclose(_paid(q, rt - da), traces[f"{role}_pnl_eur"], rtol=0, atol=1e-7)
        expected_rt = traces["actual_settlement"] - _IMPACT * (q - traces["actual_filled_mwh"])
        np.testing.assert_allclose(rt, expected_rt, rtol=0, atol=1e-8, err_msg=f"{role} RT sensitivity")
    return traces, runs, summaries["actual"]["data_fingerprint"]


def _quote_inputs(outdir, report, traces):
    clean_path = outdir / "clean_predictions.parquet"
    pinned_path = outdir / "absolute_production_forecasts.parquet"
    for label, path in (("clean_predictions", clean_path), ("absolute_production_forecasts", pinned_path)):
        if _digest(path) != report[f"{label}_sha256"]:
            raise ValueError(f"The {label} tape differs from the evaluated extension.")
    clean = pd.read_parquet(clean_path, columns=["buy_cap", "sell_cap", "da", "settlement", "da_hat", "settlement_hat"])
    pinned = pd.read_parquet(pinned_path, columns=["da", "settlement", "spread_hat"])
    clean, pinned = clean.loc[traces.index], pinned.loc[traces.index]
    np.testing.assert_allclose(pinned["settlement"] - pinned["da"], pinned["spread_hat"], rtol=0, atol=1e-9)
    np.testing.assert_allclose(clean[["da", "settlement"]], traces[["actual_da", "actual_settlement"]],
                               rtol=0, atol=1e-8)
    bases = pd.DataFrame({
        "pinned_basis": pinned["spread_hat"],
        "clean_basis": clean["settlement_hat"] - clean["da_hat"],
        "hybrid_basis": pinned["settlement"] - clean["da_hat"],
        "realized_basis": traces["actual_settlement"] - traces["actual_da"],
    }, index=traces.index)
    columns = clean[["buy_cap", "sell_cap"]].join(bases)
    if not np.isfinite(columns.to_numpy(dtype=float)).all():
        raise ValueError("Cap, basis forecast or outcome missing on a paired delivery hour.")
    return columns


def _position_cases(hybrid, pinned):
    h_active, p_active = hybrid != 0, pinned != 0
    both = h_active & p_active
    same = np.sign(hybrid) == np.sign(pinned)
    return {
        "opposite_signs": both & ~same,
        "hybrid_only": h_active & ~p_active,
        "pinned_only": p_active & ~h_active,
        "same_sign_different_size": both & same & (hybrid != pinned),
        "same_sign_equal_size": both & same & (hybrid == pinned),
        "both_idle": ~h_active & ~p_active,
    }


def _cash_components(frame):
    h, p = (frame[f"{role}_filled_mwh"].to_numpy() for role in ("hybrid", "pinned"))
    position = (h - p) * frame["realized_basis"]
    da = _paid(h, frame["actual_da"] - frame["hybrid_da"]) - _paid(p, frame["actual_da"] - frame["pinned_da"])
    rt = (_paid(h, frame["hybrid_settlement"] - frame["actual_settlement"])
          - _paid(p, frame["pinned_settlement"] - frame["actual_settlement"]))
    delta = frame["hybrid_pnl_eur"] - frame["pinned_pnl_eur"]
    np.testing.assert_allclose(position + da + rt, delta, rtol=0, atol=1e-7, err_msg="Hourly cash identity")
    return pd.DataFrame(dict(zip(_CASH, (delta, position, da, rt), strict=True)), index=frame.index)


def _scoped_metrics(frame, excluded_days):
    days = frame.index.normalize()
    count = len(days.unique())
    metrics = {"days": count, "hours": len(frame)}
    for name in _CASH:
        cash = float(frame[name].sum())
        metrics[f"{name}_total"] = cash
        metrics[f"{name}_per_day"] = cash / count

    keep = ~days.isin(excluded_days)
    if keep.any():
        kept = len(days[keep].unique())
        metrics["ex_top5_days"] = kept
        for name in _CASH:
            metrics[f"ex_top5_{name}_per_day"] = float(frame.loc[keep, name].sum()) / kept

    for role in _ROLES:
        fills = frame[f"{role}_filled_mwh"].abs()
        n_active = int(fills.ne(0).sum())
        metrics[f"{role}_abs_net_filled_mwh"] = float(fills.sum())
        metrics[f"{role}_active_hours"] = n_active
        metrics[f"{role}_mean_abs_net_fill_mwh_per_hour"] = float(fills.mean())
        if n_active:
            metrics[f"{role}_mean_abs_net_fill_mwh_per_active_hour"] = float(fills.sum() / n_active)
        metrics[f"{role}_pnl_eur_per_day"] = float(frame[f"{role}_pnl_eur"].sum()) / count

    h, p = (frame[f"{role}_filled_mwh"].to_numpy() for role in ("hybrid", "pinned"))
    cases = _position_cases(h, p)
    cases["overnight_hybrid_only"] = cases["hybrid_only"] & (frame.index.hour < 6)
    for name, mask in cases.items():
        metrics[f"{name}_hours"] = int(mask.sum())
        metrics[f"{name}_hybrid_abs_net_mwh"] = float(np.abs(h[mask]).sum())
        metrics[f"{name}_pinned_abs_net_mwh"] = float(np.abs(p[mask]).sum())
        metrics[f"{name}_absolute_position_gap_mwh"] = float(np.abs(h[mask] - p[mask]).sum())
        metrics[f"{name}_position_eur_per_day"] = float(frame.loc[mask, "position_eur"].sum()) / count
        if mask.any():
            metrics[f"{name}_mean_absolute_position_gap_mwh_per_hour"] = float(np.abs(h[mask] - p[mask]).mean())

    basis = frame["realized_basis"].to_numpy()
    for role in _MODELS:
        forecast = frame[f"{role}_basis"].to_numpy()
        metrics[f"{role}_basis_mae_eur_mwh"] = float(np.abs(basis - forecast).mean())
        metrics[f"{role}_basis_sign_accuracy"] = float(np.mean(np.sign(basis) == np.sign(forecast)))
        if basis.std() and forecast.std():
            metrics[f"{role}_basis_correlation"] = float(np.corrcoef(basis, forecast)[0, 1])
    return metrics


class _ArtifactReadback:
    name = "grid_extension_hybrid_minus_pinned_attribution"
    DEFAULTS = {}

    def fit_predict(self, split, params):
        return np.zeros(len(split.test_df))


class _GapProblem:
    name = "grid_extension_production_gap"
    metric_name = "hybrid_minus_pinned_eur_per_day"
    higher_is_better = True

    def __init__(self, frame, fingerprint):
        self.frame, self.fingerprint = frame.assign(**{_TIME: frame.index}), fingerprint
        self.caps = {
            f"buy_{b:g}_sell_{s:g}": (b, s)
            for b, s in frame[["buy_cap", "sell_cap"]].drop_duplicates().itertuples(index=False, name=None)
        }

    def load_split(self, zone):
        if zone != "dev":
            raise ValueError("Artifact attribution uses the harness dev zone.")
        return DatasetSplit(zone, self.frame.iloc[:0], self.frame, "realized_basis", _TIME,
                            ["buy_cap", "sell_cap", *[f"{role}_basis" for role in _MODELS]], _HOURS)

    def score(self, split, y_pred):
        frame = split.test_df
        cash = _cash_components(frame)
        frame = frame.join(cash)
        daily = cash["delta_eur"].groupby(cash.index.normalize(), sort=False).sum()
        dropped = daily.nlargest(5).index
        scopes = {"all": frame}
        for name, (buy, sell) in self.caps.items():
            scopes[name] = frame.loc[frame["buy_cap"].eq(buy) & frame["sell_cap"].eq(sell)]
        metrics = {f"{scope}|{key}": value for scope, rows in scopes.items()
                   for key, value in _scoped_metrics(rows, dropped).items()}
        actual = daily.index.strftime("%Y-%m-%d").tolist()
        fingerprint = compute_data_fingerprint(self.name, split.zone, actual, daily.to_numpy(),
                                               {"replay_source": self.fingerprint})
        return EvaluationOutput(self.metric_name, True, actual, daily.to_numpy(), fingerprint,
                                extra_metrics=metrics, timestamps=frame.index.strftime("%Y-%m-%dT%H:%M:%SZ").tolist(),
                                hourly_results=cash.to_dict(orient="list"))


def evaluate_gap(outdir: Path, runs_dir: Path) -> dict:
    source = _read_json(outdir / "extension.json")
    traces, runs, source_fingerprint = _aligned_artifacts(source, runs_dir)
    forecasts = _quote_inputs(outdir, source, traces)
    problem = _GapProblem(traces.join(forecasts), source_fingerprint)
    summary, _ = run_evaluation(problem, _ArtifactReadback(), runs_dir=runs_dir, check_causality=True,
                                note="grid-extension:observed-position-DA-RT-cash-identity:K=0.02")
    expected = source["portfolio"]["scenarios"]["0.02"]["hybrid"]["pinned_selector"]
    if not np.isclose(summary.mean_score, expected["delta_eur_day"], rtol=0, atol=1e-6):
        raise ValueError("Diagnostic mean differs from the original paired hybrid-minus-pinned gate.")
    groups = {}
    for key, value in summary.extra_metrics.items():
        scope, metric = key.split("|", maxsplit=1)
        groups.setdefault(scope, {})[metric] = value
    report = {
        "run_id": summary.run_id,
        "source_runs": runs,
        "source_fingerprint": source_fingerprint,
        "window": source["window"],
        "settlement_impact": _IMPACT,
        "identity": "Hybrid minus pinned cash = position difference at observed spread + exact DA re-clear "
                    "difference + modeled incremental RT impact difference.",
        "position_classes": "Opposite signs, hybrid only, pinned only, same sign with different size, same sign "
                            "with equal size, and both idle are mutually exclusive. Overnight hybrid-only repeats "
                            "the corresponding 00:00–05:59 UTC subset. Absolute MWh refers to net settled position.",
        "basis": "Pinned uses its recorded spread. Hybrid uses pinned settlement minus clean DA. Clean uses clean "
                 "settlement minus clean DA. Compare to signed observed settlement minus DA, including zeros.",
        "ex_top5": "Remove the five highest full-sample hybrid-minus-pinned daily PnL deltas for every cap group.",
        "interpretation": "The position component includes the joint effects of forecasts, selection, limits and size. "
                          "The decomposition is an accounting identity. Cap and delivery dates also vary together.",
        "metrics": groups,
    }
    _write_json(outdir / "prod_gap.json", report)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--outdir", type=Path, required=True)
    parser.add_argument("--runs-dir", type=Path, required=True)
    args = parser.parse_args()
    evaluate_gap(args.outdir, args.runs_dir)
