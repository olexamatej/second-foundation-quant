"""Gate-engine backtest of the curve-shape remap of Ŝ (history, 550 d, 60/180 MW, v2rs book agg20_0.5).

Ŝ' = c1*Ŝ + c2*mv, mv = E[curve price move | short ~ N(Ŝ/K_LIN, 1500^2)], c fitted walk-forward (expanding,
monthly, training months only) and rescaled to std(Ŝ) on training, so only direction/ranking changes, not size scale.
Variants: base, curve_p2 (gate-known: D-2 same-hour curve shifted by blend/announced changes), curve_true
(diagnostic: actual D zero-team curve = upper bound for a perfect curve reconstruction).
Settlement = research/thermal_feeds/evaluate.settle (zero-team re-clear, realised - 0.028*net).

  nice -n 19 uv run python -I research/sim_realised/backtest.py
"""
from __future__ import annotations
import sys
from multiprocessing import Pool
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "research/sizing"))
import importlib.util  # noqa: E402
import evaluate as _ev  # research/sizing/evaluate.py (sizers), imported first as `evaluate`  # noqa: E402,F401
_spec = importlib.util.spec_from_file_location("tf_evaluate", ROOT / "research/thermal_feeds/evaluate.py")
tf = importlib.util.module_from_spec(_spec); sys.modules["tf_evaluate"] = tf; _spec.loader.exec_module(tf)
from bot import backtest as bk  # noqa: E402
from bot._v1_backtest import load_curves  # noqa: E402

OUT = Path(__file__).resolve().parent / "out"


def walk_forward_remap(m: pd.DataFrame, col: str) -> np.ndarray:
    """Pure: per month, fit sp ~ s_base + m[col] on all earlier months; rescale to std(s_base) on training."""
    mon = m["delivery_utc"].dt.to_period("M")
    out = m["s_base"].to_numpy(float).copy()
    for mo in sorted(mon.unique()):
        tr, te = (mon < mo).to_numpy(), (mon == mo).to_numpy()
        if tr.sum() < 24 * 60:
            continue  # < 2 months of training: keep base
        X = np.column_stack([m.loc[tr, "s_base"], m.loc[tr, col]])
        b, *_ = np.linalg.lstsq(X, m.loc[tr, "sp"], rcond=None)
        fit_tr = X @ b
        scale = m.loc[tr, "s_base"].std() / fit_tr.std()
        out[te] = scale * (np.column_stack([m.loc[te, "s_base"], m.loc[te, col]]) @ b)
    return out


def main():
    m = pd.read_parquet(OUT / "exante_hist.parquet").sort_values("delivery_utc", ignore_index=True)
    V = {"base": np.zeros(len(m))}
    for name, col in (("curve_p2", "mv_p2"), ("curve_true", "mv1500")):
        V[name] = walk_forward_remap(m, col) - m["s_base"].to_numpy()
    for k, x in V.items():
        m["d_" + k] = x
        print(f"{k:10s} ΔŜ sd {x.std():.2f} side flips {np.mean(np.sign(m.s_base + x) != np.sign(m.s_base)):.1%}")
    archive = bk.newest_archive(bk.DEFAULT_HISTORY)
    prices, curves = bk.load_prices(archive), load_curves(archive)
    curves = {t: curves[t] for t in m["delivery_utc"] if t in curves}
    px = prices.set_index("delivery_utc")
    jobs = [("agg20_0.5", var, L) for L in (180.0, 60.0) for var in V]
    res = {}
    with Pool(3, initializer=tf._init, initargs=(m, px, curves)) as pool:
        for sz, var, L, d in pool.imap_unordered(tf.settle, jobs):
            res[(var, L)] = d
    rows = []
    for (var, L), d in sorted(res.items()):
        b = res[("base", L)]; x = (d - b).dropna(); n_ho = int(round(len(x) * 0.3))
        q = pd.PeriodIndex(pd.to_datetime(x.index.astype(str)), freq="Q").astype(str)
        row = {"MW": L, "variant": var, "base_eur_d": b.mean(), "delta_eur_d": x.mean(), "t": tf.tstat(x),
               "pct_pos": (x > 0).mean(), "holdout30_delta": x.iloc[-n_ho:].mean(), "holdout30_t": tf.tstat(x.iloc[-n_ho:]),
               "days": len(x)}
        for qq in sorted(set(q)):
            row[qq] = x[q == qq].mean()
        rows.append(row)
        pd.DataFrame({"day": x.index, "delta": x.values}).to_csv(OUT / f"daily_{var}_{L:g}.csv", index=False)
    s = pd.DataFrame(rows)
    s.to_csv(OUT / "summary_hist.csv", index=False)
    pd.set_option("display.width", 250)
    print(s.round(2).to_string())


if __name__ == "__main__":
    main()
