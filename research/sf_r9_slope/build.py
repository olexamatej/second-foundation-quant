"""sf_r9_slope build (method adapted from the uncommitted research/dayside2_diag/build.py): hourly Ŝ ingredients (production v2/v2r code) + realised structural components, history + live.

  nice .venv/bin/python -I research/sf_r9_slope/build.py  -> data/sf_r9_slope/{hist,live}_hourly.parquet
No API calls. Live inputs = GET caches /tmp/sfrefit (round data) + /tmp/sfrefit2 (gate feeds), as sf_shadow.
"""
from __future__ import annotations

import glob
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT, ROOT / "research/sf60_refit2"):
    sys.path.insert(0, str(p))
from bot import _v1_core as v1, _v2_core as core, _v2r_core as core_r, strategy_v2 as v2  # noqa: E402

OUT = ROOT / "data/sf_r9_slope"
OUT.mkdir(parents=True, exist_ok=True)
LAM = v2.LAM
KS = list(core.TARGETS)  # solar, wind, load, thermal


def pieces(model: dict, I: np.ndarray, F: np.ndarray) -> dict:
    """Additive split of Ŝ_v2 = rest + P_const + Σ P_k, plus raw ê_k (GW)."""
    m = model["base"] if "base" in model else model
    beta, mu, sd = m["final"]
    g = beta[-1] / sd[-1]
    e = {k: v1.ridge_predict(mm, I) for k, mm in zip(KS, m["imb"])}
    sst = m["c"][0] + sum(m["c"][i + 1] * e[k] for i, k in enumerate(KS))
    s_v2 = v1.ridge_predict(m["final"], np.column_stack([F, sst]))
    out = {"v2": s_v2, "P_const": np.full(len(s_v2), g * (m["c"][0] - mu[-1]))}
    for i, k in enumerate(KS):
        out[f"eh_{k}"] = e[k]
        out[f"Pt_{k}"] = m["c"][i + 1] * e[k]          # raw structural prediction, €/MWh
        out[f"P_{k}"] = g * m["c"][i + 1] * e[k]       # its contribution inside Ŝ
    out["rest"] = s_v2 - out["P_const"] - sum(out[f"P_{k}"] for k in KS)
    out["g"] = np.full(len(s_v2), g)
    return out


def hist() -> pd.DataFrame:
    a = core.training_arrays()
    L = core_r.history_lag()
    t = pd.DatetimeIndex(pd.to_datetime(a["t"], utc=True))
    day = t.floor("D")
    rows = []
    for d in sorted(day[(day >= pd.Timestamp("2023-07-01", tz="UTC")) & (day < pd.Timestamp("2025-01-01", tz="UTC"))].unique()):
        cutoff = int((d - pd.Timedelta(hours=12)).value)
        model = core_r.fitted(cutoff, True, LAM)
        assert (a["t"][a["t"] < cutoff] < cutoff).all()
        te = np.asarray(day == d)
        cols = [a["I_names"].index(n) for n in model["base"]["I_names"]]
        P = pieces(model, a["I"][te][:, cols], a["F"][te])
        ov = core_r.overlay(model, np.nan_to_num(L[te], nan=np.nan)) if np.isfinite(L[te]).all() else np.zeros(te.sum())
        r = pd.DataFrame(P, index=t[te])
        r["ov"] = ov
        r["spread"] = a["s"][te]
        for i, k in enumerate(KS):
            r[f"e_{k}"] = a["E"][te][:, i]
        rows.append(r)
    H = pd.concat(rows)
    recf = sorted(glob.glob(str(ROOT / "runs/research/sizing/v2rb/rec_*.parquet"))) or sorted(
        glob.glob("/home/dev/projects/personal/sfq-worktrees/wsf-oos/runs/research/sizing/v2rb/rec_*.parquet"))  # read-only copy
    rec = pd.concat([pd.read_parquet(f) for f in recf])
    rec = rec.drop_duplicates("delivery_utc").set_index(pd.to_datetime(rec.drop_duplicates("delivery_utc").delivery_utc, utc=True))
    H["drift"] = rec["drift"].reindex(H.index).fillna(0.0).to_numpy()
    H["rec_shat"] = rec["s_hat"].reindex(H.index).to_numpy()
    H["th"] = 0.0
    return H


def live() -> pd.DataFrame:
    import livedata as ld
    _, mk, rf = ld.round_data()
    allsp = pd.concat([v1.history_spreads(), ld.live_spreads()[["delivery_utc", "spread"]]], ignore_index=True)
    allsp["delivery_utc"] = pd.to_datetime(allsp.delivery_utc, utc=True)
    t_end = int(core.training_arrays()["t"].max()) + 1
    rows, miss = [], []
    for d in pd.date_range("2025-01-10", "2026-08-05", freq="D", tz="UTC"):
        b = ld.brief(d)
        if len(b["outlook"]) < 24 or "_forecasts" not in b:
            miss.append(str(d.date())); continue
        gate = d - pd.Timedelta(hours=12)
        sp = allsp[allsp.delivery_utc < gate]
        assert (sp.delivery_utc < gate).all()
        day = v2.day_frame(b, sp)
        if day is None:
            miss.append(str(d.date())); continue
        lag = core_r.lag1_features(sp, day["delivery_utc"].dt.floor("D"))
        lag = day[["delivery_utc"]].merge(lag, on="delivery_utc", how="left")[list(core_r.LAG1_COLS)].to_numpy(float)
        if not np.isfinite(lag).all():
            miss.append(str(d.date())); continue
        cutoff = min(int(gate.value), t_end)
        extras = all(c in day.columns and day[c].notna().all() for c in core.EXTRA_COLS)
        model = core_r.fitted(cutoff, extras, LAM)
        m = model["base"]
        dv = core.with_da_view(day)
        I = core.imbalance_features(dv, [c for c in core.EXTRA_COLS if c in m["I_names"]]).reindex(columns=m["I_names"]).to_numpy()
        F = v1.features(day, v1.providers(day.columns)).reindex(columns=m["F_names"]).to_numpy()
        if not (np.isfinite(I).all() and np.isfinite(F).all()):
            miss.append(str(d.date())); continue
        r = pd.DataFrame(pieces(model, I, F), index=pd.DatetimeIndex(day["delivery_utc"]))
        r["ov"] = core_r.overlay(model, lag)
        # realised imbalances vs the DA view (same definition as core.TARGETS on the archive)
        act = {"solar": "solar_mw", "wind": "wind_mw", "load": "demand_mw", "thermal": "thermal_available_mw"}
        for k in KS:
            vals = []
            for i, ts in enumerate(r.index):
                f = rf.get(ts)
                a_ = f.get(act[k]) if f and f.get("realised_available") else None
                view = dv["thermal_announced_mw"].iloc[i] if k == "thermal" else dv[f"{k}_da"].iloc[i]
                vals.append((a_ - view) / 1000.0 if a_ is not None else np.nan)
            r[f"e_{k}"] = vals
        sp_d = [(mk[ts]["settlement_price_eur_mwh"] - mk[ts]["day_ahead_price_eur_mwh"])
                if ts in mk and mk[ts].get("realised_available") and mk[ts].get("settlement_price_eur_mwh") is not None else np.nan
                for ts in r.index]
        r["spread"] = sp_d
        rows.append(r)
    print("live days", len(rows), "missing", len(miss), miss[:10])
    Lv = pd.concat(rows)
    sf = pd.read_parquet(ROOT / "data/shat_full.parquet")
    sf.index = pd.to_datetime(sf.delivery_utc, utc=True)
    Lv["drift"] = sf["drift"].reindex(Lv.index).to_numpy()
    Lv["th"] = sf["thermal"].reindex(Lv.index).to_numpy()
    Lv["logged_v2r"] = sf["logged_v2r"].reindex(Lv.index).to_numpy()
    Lv["sf_v2r"] = sf["s_v2r"].reindex(Lv.index).to_numpy()
    # krejzac components
    kr = []
    for f in sorted(glob.glob(str(ROOT / "data/krejzac/days/*.json"))):
        x = json.load(open(f))
        for h in x["hours"]:
            c = h.get("spread_components_eur_mwh") or {}
            kr.append(dict(t=pd.Timestamp(h["delivery_utc"]), k_spread=h.get("spread_eur_mwh"), drv=h.get("dominant_driver"),
                           cap=x.get("cap_mw"), **{f"kc_{k}": c.get(k) for k in ("wind", "solar", "load", "thermal", "residual")}))
    kr = pd.DataFrame(kr).set_index("t")
    kr.index = pd.to_datetime(kr.index, utc=True)
    return Lv.join(kr, how="left")


if __name__ == "__main__":
    which = sys.argv[1:] or ["live", "hist"]
    if "live" in which:
        live().to_parquet(OUT / "live_hourly.parquet")
    if "hist" in which:
        hist().to_parquet(OUT / "hist_hourly.parquet")
