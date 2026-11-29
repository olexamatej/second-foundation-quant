"""Live check of the curve model and decomposition of the live D-hat bias.

For each live day D (curves with team orders from the local caches, outlook from the dashboard weather API):
  da_live   = clearing of the released live curve (includes all teams' orders)
  da0_strip = the same curve with team orders removed (rules of research/scripts/live_impact/teams.py) and the
              1200 bucket replaced by the mean load forecast -> zero-team DA estimate for the *actual* day
  da0_pred  = curve model: template = stripped live curve of D-2, scaled by D's gate forecasts (fuel ratio 1,
              live quotes are not cached) -> gate-legal D-hat
  dhat_live = the live bot's D-hat (runs/live/v2rd_dhat.jsonl copy, --dhat)
Bias split: dhat_live - da_live = (dhat_live - da0_strip) [model error] + (da0_strip - da_live) [team orders].
Run: uv run python -I research/sim_curves/live.py [--dhat /tmp/sfx/shadow/v2rd_dhat.jsonl]
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import curves as cv  # noqa: E402

CACHES = [ROOT / "research/scripts/live_impact/cache", ROOT / "data/orders_decode/curves",
          ROOT / "research/own_impact/cache"]
OUT = HERE / "out" / "live"


def curve_files() -> dict[str, Path]:
    out = {}
    for c in CACHES:
        for f in sorted(c.glob("curves_*.json")):
            out[f.stem.split("_")[1]] = f
    return out


def strip_teams(products: list[dict]) -> dict[pd.Timestamp, tuple[cv.Hour, cv.Hour]]:
    """Per hour: (full split, split with team steps removed). Team rules as in live_impact/teams.py."""
    raw = {}
    sprice, dprice = Counter(), Counter()
    for pr in products:
        p = np.asarray(pr["price_eur_mwh"], float)
        S = np.asarray(pr["cumulative_supply_mw"], float)
        D = np.asarray(pr["cumulative_demand_mw"], float)
        dS = np.diff(S, prepend=0.0)
        dD = D - np.r_[D[1:], 0.0]
        raw[pd.Timestamp(pr["delivery_start"])] = (p, S, D, dS, dD)
        for x in np.round(p[dS > 1e-6], 4):
            sprice[x] += 1
        for x in np.round(p[(dD > 1e-6) & (p < cv.CAP)], 4):
            dprice[x] += 1
    nh = len(raw)
    out = {}
    for t, (p, S, D, dS, dD) in raw.items():
        on = np.abs(p * 10 - np.round(p * 10)) < 1e-6
        pr4 = np.round(p, 4)
        sc = np.array([sprice[x] for x in pr4])
        dc = np.array([dprice[x] for x in pr4])
        team_s = (dS > 1e-6) & ((p < -89.85) | (on & ~((p >= -18.85) & (p <= -0.35))) | (~on & (sc <= 4) & (dS <= 20.001)))
        team_d = (dD > 1e-6) & (p < cv.CAP) & (~on | (dc <= nh // 2))
        dS2 = np.where(team_s, 0.0, dS)
        dD2 = np.where(team_d, 0.0, dD)
        S2 = np.cumsum(dS2)
        D2 = np.cumsum(dD2[::-1])[::-1]
        out[t] = (cv.split(p, S, D), cv.split(p, S2, D2))
    return out


def load_dhat(path: Path) -> pd.Series:
    d = {}
    for line in path.read_text().splitlines():
        try:
            r = json.loads(line)
            d[pd.Timestamp(r["delivery_utc"]).tz_convert("UTC")] = float(r["d_hat"])
        except Exception:
            continue
    return pd.Series(d).sort_index()


def run(dhat_path: Path | None):
    w = pd.read_parquet(OUT / "weather.parquet")
    files = curve_files()
    days = sorted(files)
    split = {d: strip_teams(json.loads(files[d].read_text())["products"]) for d in days}
    rows = []
    for d in days:
        D = pd.Timestamp(d, tz="UTC")
        r = (D - pd.Timedelta(days=2)).date().isoformat()
        for t, (full, strip) in split[d].items():
            if t not in w.index:
                continue
            res_f, load_f = cv.forecasts_row(w.loc[t])
            th = float(w.loc[t, "thermal_announced_mw"])
            da_live = cv.clear_hour(full)[0]
            s0 = cv.Hour(strip.res_p, strip.res_mw, strip.th_p, strip.th_mw, strip.el_p, strip.el_mw, load_f)
            row = {"t": t, "da_live": da_live, "da0_strip": cv.clear_hour(s0)[0],
                   "team_cap_mw": full.cap_mw - load_f,
                   "team_sell_mw": full.th_mw.sum() + full.res_mw.sum() - strip.th_mw.sum() - strip.res_mw.sum(),
                   "team_buy_lim_mw": full.el_mw.sum() - strip.el_mw.sum()}
            tt = t - pd.Timedelta(days=2)
            if r in split and tt in split[r]:
                T = split[r][tt][1]
                P = cv.predict_hour(T, np.zeros(len(T.th_p), int), (1.0, 1.0), res_f, th, load_f)
                row["da0_pred"] = cv.clear_hour(P)[0]
                row["imp_buy_pred"] = cv.slope_at(P, "buy", 180.0)
                row["imp_sell_pred"] = cv.slope_at(P, "sell", 180.0)
            row["imp_buy_live"] = cv.slope_at(full, "buy", 180.0)
            row["imp_sell_live"] = cv.slope_at(full, "sell", 180.0)
            rows.append(row)
    df = pd.DataFrame(rows).set_index("t").sort_index()
    if dhat_path and dhat_path.exists():
        df["dhat_live"] = load_dhat(dhat_path).reindex(df.index)
    df.to_parquet(OUT / "live_hours.parquet")
    return df


def report(df: pd.DataFrame):
    print(f"live hours {len(df)}  {df.index.min()} .. {df.index.max()}")
    print(f"team orders: cap-buy est mean {df.team_cap_mw.mean():.0f} MW, limit buys {df.team_buy_lim_mw.mean():.0f}, "
          f"sells {df.team_sell_mw.mean():.0f}")
    tm = df.da0_strip - df.da_live
    print(f"team impact on DA (da0_strip - da_live): mean {tm.mean():.2f}  median {tm.median():.2f}  sd {tm.std():.2f}")
    e = df.da0_pred - df.da_live
    e0 = df.da0_pred - df.da0_strip
    print(f"curve D-hat vs live DA:    bias {e.mean():.2f} MAE {e.abs().mean():.2f} RMSE {np.sqrt((e**2).mean()):.2f} med {e.abs().median():.2f}  n {e.notna().sum()}")
    print(f"curve D-hat vs zero-team:  bias {e0.mean():.2f} MAE {e0.abs().mean():.2f} RMSE {np.sqrt((e0**2).mean()):.2f}")
    if "dhat_live" in df:
        x = df.dropna(subset=["dhat_live", "da0_pred"])
        b = x.dhat_live - x.da_live
        print(f"\nlive bot D-hat (n {len(x)}): bias vs live DA {b.mean():.2f}  MAE {b.abs().mean():.2f}")
        print(f"  = model error vs zero-team {(x.dhat_live - x.da0_strip).mean():.2f} + team orders {(x.da0_strip - x.da_live).mean():.2f}")
        c = x.da0_pred - x.da_live
        print(f"  curve D-hat on same hours: bias {c.mean():.2f}  MAE {c.abs().mean():.2f}")
        m = x.index.to_period("M")
        print(pd.DataFrame({"bot_bias": b, "team": x.da0_strip - x.da_live, "bot_vs_zero": x.dhat_live - x.da0_strip,
                            "curve_bias": c, "bot_mae": b.abs(), "curve_mae": c.abs()}).groupby(m).mean().round(2).to_string())
    for s in ("buy", "sell"):
        y = df.dropna(subset=[f"imp_{s}_pred"])
        print(f"impact180 {s}: pred mean {y[f'imp_{s}_pred'].mean():.2f} live mean {y[f'imp_{s}_live'].mean():.2f} "
              f"spearman {y[f'imp_{s}_pred'].rank().corr(y[f'imp_{s}_live'].rank()):.3f}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--dhat", type=Path, default=Path("/tmp/sfx/shadow/v2rd_dhat.jsonl"))
    a = ap.parse_args()
    report(run(a.dhat))
