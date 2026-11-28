"""Persistence nowcast overlay (README pre-registration). Builds out/rec_nowcast.parquet = A's rec with
s_hat + Σ c_tech · a_tech · ρ_tech^lead · x_tech(D), x = mean OOS ridge residual over D−1 08..10 UTC.

  .venv/bin/python -I research/sf_ideas/nowcast/nowcast.py
"""
from __future__ import annotations

import glob
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))

from bot import _v1_core as v1, _v2_core as v2, strategy_v2  # noqa: E402

TECHS = ("solar", "wind", "load")  # = first three of v2.TARGETS
HOUR_NS = pd.Timedelta(hours=1).value
RHOS = np.round(np.arange(0.80, 0.991, 0.01), 2)


def residuals() -> pd.DataFrame:
    """OOS r_tech = e − ê (GW) per hour, ê from v2.fitted at each delivery month's first gate (extras on)."""
    a = v2.training_arrays()
    t = pd.DatetimeIndex(pd.to_datetime(a["t"], utc=True))
    out = []
    month = t.tz_convert(None).to_period("M")
    for m in month.unique():
        rows = np.flatnonzero(month == m)
        first = pd.Timestamp(m.start_time, tz="UTC").value - 12 * HOUR_NS
        if first <= a["t"][0] + 90 * 24 * HOUR_NS:
            continue
        mod = v2.fitted(first, True, strategy_v2.LAM)
        cols = [a["I_names"].index(n) for n in mod["I_names"]]
        I = a["I"][rows][:, cols]
        rec = {"t": t[rows]}
        for k, tech in enumerate(TECHS):
            rec[f"r_{tech}"] = a["E"][rows, k] - v1.ridge_predict(mod["imb"][k], I)
            rec[f"c_{tech}"] = np.full(len(rows), mod["c"][k + 1])
        out.append(pd.DataFrame(rec))
    return pd.concat(out).set_index("t").sort_index()


def design(r: pd.DataFrame) -> pd.DataFrame:
    """Per (D,h): x_tech(D) = mean r_tech(D−1, 08..10), lead, target r_tech(D,h), c_tech."""
    day = r.index.floor("D")
    morn = r[(r.index.hour >= 8) & (r.index.hour <= 10)]
    x = morn.groupby(morn.index.floor("D"))[[f"r_{k}" for k in TECHS]].agg(["mean", "count"])
    x.index = x.index + pd.Timedelta(days=1)  # D−1 morning → predictor for D
    d = r.copy()
    for k in TECHS:
        xm = x[(f"r_{k}", "mean")].where(x[(f"r_{k}", "count")] == 3)
        d[f"x_{k}"] = xm.reindex(day).to_numpy()
    d["lead"] = 24 + d.index.hour - 9
    return d


def fit(d: pd.DataFrame, tech: str) -> tuple[float, float]:
    """a, ρ minimising Σ (r − a ρ^lead x)² on the given rows."""
    g = d.dropna(subset=[f"x_{tech}", f"r_{tech}"])
    best = None
    for rho in RHOS:
        z = g[f"x_{tech}"].to_numpy() * rho ** g["lead"].to_numpy()
        y = g[f"r_{tech}"].to_numpy()
        a = float(z @ y / (z @ z))
        sse = float(((y - a * z) ** 2).sum())
        if best is None or sse < best[2]:
            best = (a, float(rho), sse)
    return best[0], best[1]


def main() -> None:
    d = design(residuals())
    tr = d[(d.index >= "2023-07-01") & (d.index < "2024-01-01")]
    adj = np.zeros(len(d))
    lines = []
    for tech in TECHS:
        a, rho = fit(tr, tech)
        z = d[f"x_{tech}"].to_numpy() * rho ** d["lead"].to_numpy()
        rhat = a * z
        te = d.index >= "2024-01-01"
        ok = te & np.isfinite(rhat) & np.isfinite(d[f"r_{tech}"].to_numpy())
        cr = np.corrcoef(rhat[ok], d[f"r_{tech}"].to_numpy()[ok])[0, 1]
        okt = (~te) & np.isfinite(rhat)
        crt = np.corrcoef(rhat[okt], d[f"r_{tech}"].to_numpy()[okt])[0, 1]
        use = abs(a * rho ** 15) * np.nanstd(d[f"x_{tech}"]) >= 0.01
        lines.append(f"{tech}: a {a:+.3f} rho {rho:.2f} a·rho^15 {a * rho ** 15:+.3f} a·rho^38 {a * rho ** 38:+.3f} "
                     f"corr(r̂,r) 2023H2(in) {crt:+.3f} 2024(oos) {cr:+.3f} use {use}")
        if use:
            adj += np.nan_to_num(d[f"c_{tech}"].to_numpy() * rhat)
    d["adj"] = adj
    rec = pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(str(ROOT / "runs/research/sizing/rec_*.parquet")))])
    rec = rec.drop_duplicates("delivery_utc").sort_values("delivery_utc", ignore_index=True)
    a_ = d["adj"].reindex(pd.DatetimeIndex(rec["delivery_utc"])).fillna(0.0).to_numpy()
    # screen: corr of overlay with the residual of A's Ŝ (spread − s_hat) on 2024
    sp = v2.history_frame()["spread_eur_mwh"].reindex(pd.DatetimeIndex(rec["delivery_utc"])).to_numpy()
    res = sp - rec["s_hat"].to_numpy()
    for name, m in (("2023H2", rec["delivery_utc"] < pd.Timestamp("2024-01-01", tz="UTC")),
                    ("2024", rec["delivery_utc"] >= pd.Timestamp("2024-01-01", tz="UTC"))):
        m = m.to_numpy() & np.isfinite(res) & (a_ != 0)
        c = np.corrcoef(a_[m], res[m])[0, 1]
        hit0 = np.mean(np.sign(rec["s_hat"].to_numpy()[m]) == np.sign(sp[m]))
        hit1 = np.mean(np.sign(rec["s_hat"].to_numpy()[m] + a_[m]) == np.sign(sp[m]))
        flips = np.mean(np.sign(rec["s_hat"].to_numpy()[m] + a_[m]) != np.sign(rec["s_hat"].to_numpy()[m]))
        lines.append(f"screen {name}: n {m.sum()} corr(adj, spread−Ŝ_A) {c:+.4f} (t≈{c * np.sqrt(m.sum()):.1f}) "
                     f"sd(adj) {a_[m].std():.2f} €/MWh  hit {hit0:.3f}→{hit1:.3f}  side flips {flips:.3f}")
    rec["s_hat"] = rec["s_hat"] + a_
    (HERE / "out").mkdir(exist_ok=True)
    rec.to_parquet(HERE / "out" / "rec_nowcast.parquet")
    txt = "\n".join(lines)
    (HERE / "fit_out.txt").write_text(txt + "\n")
    print(txt)


if __name__ == "__main__":
    main()
