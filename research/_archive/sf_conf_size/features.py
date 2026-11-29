"""Per-hour gate-known reliability features of Ŝ_v2r, exactly as the live bot builds Ŝ (frozen model, gate mask).

Columns: on (Ŝ_v2r), v2 (Ŝ_v2), ov (lag-1 overlay = on − v2), sstr (s_struct's contribution inside the final ridge,
β_struct·(s_struct − μ)/σ), rest (v2 − sstr), sstruct (raw structural spread), d_hat, th (thermal_merit adj, live
only), solar/wind/load_disp (provider std, GW), rl (residual load GW), margin (thermal headroom GW), tight,
solar/wind/load_rev (last-run revision of the DA view, MW; NaN when no feeds), retout (returning outage MW).

  live:    features.py live 2025-01-01 2026-02-28 OUT.parquet   (rebuilt GET briefs, research/sf60_refit2/livedata)
  archive: features.py arch 2023-07-01 2025-01-01 OUT.parquet   (bk.make_brief on the newest archive, as arch_rec.py)
"""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "research/sf60_refit2"))
from bot import _v1_core as v1, _v2_core as core, _v2r_core as core_r, strategy_v2 as v2, thermal_merit as tm


def feats(brief, sp, thermal):
    day = v2.day_frame(brief, sp)
    if day is None:
        return None
    lag = core_r.lag1_features(sp, day["delivery_utc"].dt.floor("D"))
    lag = day[["delivery_utc"]].merge(lag, on="delivery_utc", how="left")[list(core_r.LAG1_COLS)].to_numpy(float)
    if not np.isfinite(lag).all():
        return None
    t_end = int(core.training_arrays()["t"].max()) + 1
    cutoff = min(int(v2._gate(brief).value), t_end)
    extras = all(c in day.columns and day[c].notna().all() for c in core.EXTRA_COLS)
    model = core_r.fitted(cutoff, extras, v2.LAM); m = model["base"]
    I = core.imbalance_features(core.with_da_view(day), [c for c in core.EXTRA_COLS if c in m["I_names"]])
    I = I.reindex(columns=m["I_names"]).to_numpy()
    F = v1.features(day, v1.providers(day.columns))
    Fx = F.reindex(columns=m["F_names"]).to_numpy()
    sst = m["c"][0] + sum(m["c"][k + 1] * v1.ridge_predict(mm, I) for k, mm in enumerate(m["imb"]))
    beta, mu, sd = m["final"]
    s_v2 = v1.ridge_predict(m["final"], np.column_stack([Fx, sst]))
    sstr = beta[-1] * (sst - mu[-1]) / sd[-1]
    ov = core_r.overlay(model, lag)
    out = pd.DataFrame({"on": s_v2 + ov, "v2": s_v2, "ov": ov, "sstr": sstr, "rest": s_v2 - sstr, "sstruct": sst,
                        "d_hat": v1.ridge_predict(m["da"], Fx)}, index=pd.DatetimeIndex(day["delivery_utc"]))
    for c in ("solar_disp", "wind_disp", "load_disp", "rl", "margin"):
        out[c] = F[c].to_numpy()
    out["tight"] = 1.0 / (1.0 + np.exp((out.margin - 14.0) / 3.0))
    for c in core.EXTRA_COLS:
        out[c.replace("returning_outage_mw", "retout")] = day[c].to_numpy(float) if c in day.columns else np.nan
    out["th"] = 0.0
    if thermal:
        try:
            out["th"] = tm.spread_adjustment(brief, sp)
        except Exception:
            pass
    return out


def live(A, B, path):
    import livedata as ld
    allsp = pd.concat([v1.history_spreads(), ld.live_spreads()[["delivery_utc", "spread"]]], ignore_index=True)
    res, miss = [], []
    for day in pd.date_range(A, B - pd.Timedelta(days=1), freq="D"):
        b = ld.brief(day)
        if len(b["outlook"]) < 24 or "_forecasts" not in b:
            miss.append(str(day.date())); continue
        f = feats(b, allsp[allsp.delivery_utc < day - pd.Timedelta(hours=12)], True)
        if f is None:
            miss.append(str(day.date())); continue
        res.append(f)
    pd.concat(res).to_parquet(path); print("live days", len(res), "missing", miss)


def arch(A, B, path):
    from bot import backtest as bk
    archive = bk.newest_archive(bk.DEFAULT_HISTORY)
    tz = json.loads((archive / "manifest.json").read_text()).get("market_tz", "UTC")
    prices = bk.load_prices(archive); res = []
    for _, day in prices.groupby("delivery_day", sort=True):
        t0 = day["delivery_utc"].iloc[0]
        if not A <= t0 < B or day["realised"].isna().all():
            continue
        gate = day["gate_utc"].iloc[0]
        known = prices[(prices["end_utc"] <= gate) & prices["spread"].notna()][["delivery_utc", "spread", "da"]].reset_index(drop=True)
        f = feats(bk.make_brief(day, tz, 60.0, -500.0, 4000.0, 10), known, False)
        if f is not None:
            res.append(f)
    pd.concat(res).to_parquet(path); print("arch days", len(res))


if __name__ == "__main__":
    mode, a, b, p = sys.argv[1:5]
    A, B = pd.Timestamp(a, tz="UTC"), pd.Timestamp(b, tz="UTC")
    (live if mode == "live" else arch)(A, B, p)
