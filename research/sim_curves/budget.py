"""Error budget of the template curve model: predicted DA vs actual zero-team DA, with each component
swapped for the truth (ablation). Writes out/budget.parquet (one row per hour).
Run: uv run python -I research/sim_curves/budget.py [--lag 2]"""
from __future__ import annotations
import argparse
import sys
from pathlib import Path
import numpy as np
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import curves as cv  # noqa: E402

OUT = Path(__file__).parent / "out"


def run(lag: int = 2):
    hours, ph, q = cv.load_all()
    days = sorted({t.floor("D") for t in hours})
    rows = []
    fuel = {d: cv.fuel_at(q, d) for d in days}
    for D in days:
        r, r1 = D - pd.Timedelta(days=lag), D - pd.Timedelta(days=lag + 1)
        if fuel.get(D) is None or fuel.get(r) is None or fuel.get(r1) is None:
            continue
        cr = (fuel[D][0] / fuel[r][0], fuel[D][1] / fuel[r][1])
        # day-level block classification from template day r vs r-1 (all hours pooled)
        tr = [hours.get(r + pd.Timedelta(hours=k)) for k in range(24)]
        tr1 = [hours.get(r1 + pd.Timedelta(hours=k)) for k in range(24)]
        if any(x is None for x in tr + tr1):
            continue
        p_r1 = np.concatenate([x.th_p for x in tr1])
        for k in range(24):
            t = D + pd.Timedelta(hours=k)
            if t not in hours or t not in ph.index:
                continue
            T, A = tr[k], hours[t]
            row = ph.loc[t]
            res_f, load_f = cv.forecasts_row(row)
            cls = cv.classify_blocks(T.th_p, p_r1, fuel[r], fuel[r1])
            base = dict(t=T, fuel_cls=cls, cost_ratio=cr, res_total=res_f,
                        th_total=float(row.thermal_announced_mw), cap_mw=load_f)
            P = cv.predict_hour(**base)
            out = {"t": t, "da": float(row.day_ahead_price_eur_mwh), "spread": row.spread_eur_mwh,
                   "da_tmpl": cv.clear_hour(T)[0], "pred": cv.clear_hour(P)[0]}
            out["true_res"] = cv.clear_hour(cv.Hour(A.res_p, A.res_mw, P.th_p, P.th_mw, P.el_p, P.el_mw, P.cap_mw))[0]
            out["true_th"] = cv.clear_hour(cv.Hour(P.res_p, P.res_mw, A.th_p, A.th_mw, P.el_p, P.el_mw, P.cap_mw))[0]
            out["true_el"] = cv.clear_hour(cv.Hour(P.res_p, P.res_mw, P.th_p, P.th_mw, A.el_p, A.el_mw, P.cap_mw))[0]
            out["true_cap"] = cv.clear_hour(cv.Hour(P.res_p, P.res_mw, P.th_p, P.th_mw, P.el_p, P.el_mw, A.cap_mw))[0]
            out["true_all_but_el"] = cv.clear_hour(cv.Hour(A.res_p, A.res_mw, A.th_p, A.th_mw, P.el_p, P.el_mw, A.cap_mw))[0]
            out["recon"] = cv.clear_hour(A)[0]
            for side in ("buy", "sell"):
                out[f"imp_{side}_pred"] = cv.slope_at(P, side, 180.0)
                out[f"imp_{side}_true"] = cv.slope_at(A, side, 180.0)
            rows.append(out)
    df = pd.DataFrame(rows).set_index("t")
    df.to_parquet(OUT / f"budget_lag{lag}.parquet")
    return df


def report(df: pd.DataFrame):
    e = lambda c: df[c] - df.da
    print(f"hours {len(df)}  recon max err {e('recon').abs().max():.2e}")
    for c in ["da_tmpl", "pred", "true_res", "true_th", "true_el", "true_cap", "true_all_but_el"]:
        x = e(c)
        print(f"{c:16s} bias {x.mean():7.2f}  MAE {x.abs().mean():6.2f}  RMSE {np.sqrt((x**2).mean()):6.2f}  med|e| {x.abs().median():5.2f}")
    for s in ("buy", "sell"):
        a, b = df[f"imp_{s}_pred"], df[f"imp_{s}_true"]
        print(f"impact180 {s}: mean pred {a.mean():.2f} true {b.mean():.2f}  corr {np.corrcoef(a, b)[0,1]:.3f}  "
              f"spearman {a.rank().corr(b.rank()):.3f}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--lag", type=int, default=2)
    a = ap.parse_args()
    report(run(a.lag))
