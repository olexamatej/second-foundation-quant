"""Common R2 re-clear harness for Round 3 N3.

Uses research/sf_r5_nh/out/hours_base.pkl (253 R2 days, 2025-07-31..2026-04-25, 4484 hours 06-23 UTC).
Baseline is LIVE config: v2rs-kguard-nosolar-thermal-nuc-h13-nonight-q60 (WEAK_S=13, QMAX=60 MW).
"""
from __future__ import annotations

import glob
import json
import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path("/home/dev/projects/personal/second-foundation-quant")
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from bot import strategy_v2 as v2  # noqa: E402
from bot import strategy_v2rs as rs  # noqa: E402
from bot._v2_backtest import clear_book  # noqa: E402

NH = ROOT / "research/sf_r5_nh/out"
LO, HI = -500.0, 4000.0
KS = (0.0195, 0.0087, 0.028)
GAMMAS = {"x1 (g0)": 0.0, "x2 (g.31)": 0.31, "x3 (g.42)": 0.42, "x3lin (g.62)": 0.62}
BLOCKS = [
    ("Aug-Oct", "2025-07-31", "2025-11-01"),
    ("Nov-Jan", "2025-11-01", "2026-02-01"),
    ("Feb-Apr", "2026-02-01", "2026-05-01"),
]


def load_data():
    recs = pickle.load(open(NH / "hours_base.pkl", "rb"))
    H = pd.DataFrame([{k: v for k, v in r.items() if k not in ("p", "S", "D")} for r in recs]).set_index("t")
    day = H.index.floor("D")

    sh = pd.read_parquet(NH / "shat_full.parquet").set_index("delivery_utc")
    for c in ["s_v2", "s_v2r", "drift", "thermal", "s_final", "spread"]:
        H[c] = sh[c].reindex(H.index).to_numpy()
    H["lag1"] = H["s_v2r"] - H["s_v2"]
    assert np.allclose(np.nan_to_num(H["s_final"]), np.nan_to_num(H["s"]), atol=1e-6), "s_final != s"

    # Crowd decoded from D-1 curves (gate-legal)
    cr = pd.read_parquet(NH / "hours.parquet")
    cr.index = pd.to_datetime(cr.day).dt.tz_localize("UTC") + pd.to_timedelta(cr.hour, "h")
    for col in ["net", "crowd", "da", "vol", "load_fc"]:
        H[col] = cr[col].reindex(H.index).to_numpy()
    for col in ["net", "crowd"]:
        H[f"{col}_l1"] = cr[col].reindex(H.index - pd.Timedelta(days=1)).to_numpy()
        dm = cr[col].groupby(cr.index.floor("D")).mean()
        H[f"{col}_dm1"] = (day - pd.Timedelta(days=1)).map(dm).to_numpy()
        # Same-hour-block or day-mean absolute crowd D-1
        dm_abs = cr[col].abs().groupby(cr.index.floor("D")).mean()
        H[f"{col}_abs_dm1"] = (day - pd.Timedelta(days=1)).map(dm_abs).to_numpy()

    # D-1 morning spread (00-11 UTC, gate-legal)
    sp = sh["spread"].dropna()
    m12 = sp[sp.index.hour < 12]
    y12 = m12.groupby(m12.index.floor("D")).mean()
    H["ry12"] = (day - pd.Timedelta(days=1)).map(y12).to_numpy()

    # Calendar
    H["dow"] = H.index.dayofweek  # 0=Mon .. 5=Sat, 6=Sun
    H["is_wknd"] = H["dow"] >= 5
    H["is_sat"] = H["dow"] == 5
    H["is_sun"] = H["dow"] == 6

    # Outlook forecasts (gate-legal) + pre-R2 quantiles
    outlook_pkl = Path("/tmp/r2v_R2V2/outlook.pkl")
    if outlook_pkl.exists():
        F = pd.read_pickle(outlook_pkl)
    else:
        OL = {}
        for f in sorted(glob.glob("/tmp/sfrefit_nh/rd_*.json")):
            r = json.load(open(f))
            for o in r.get("outlook", []):
                OL[pd.Timestamp(o["delivery_start"]).tz_convert("UTC")] = o
        F = pd.DataFrame([
            dict(
                t=t,
                wind_fc=np.nanmean([o.get(f"wind_forecaster_{i}", np.nan) for i in range(1, 5)]),
                wind_sd=np.nanstd([o.get(f"wind_forecaster_{i}", np.nan) for i in range(1, 5)]),
                load_fc=np.nanmean([o.get(f"load_forecaster_{i}", np.nan) for i in range(1, 5)]),
                solar_fc=np.nanmean([o.get(f"solar_forecaster_{i}", np.nan) for i in range(1, 5)]),
            )
            for t, o in OL.items()
        ]).set_index("t").sort_index()

    F6 = F[F.index.hour >= 6]
    fd = F6.groupby(F6.index.floor("D")).mean()
    fd["wind_share"] = fd["wind_fc"] / fd["load_fc"]
    pre = fd[(fd.index >= "2025-01-01") & (fd.index < "2025-07-31")]
    q_meta = {
        "wind_fc_p33": float(pre["wind_fc"].quantile(1 / 3)),
        "wind_fc_p50": float(pre["wind_fc"].quantile(0.50)),
        "wind_fc_p67": float(pre["wind_fc"].quantile(2 / 3)),
        "wind_share_p33": float(pre["wind_share"].quantile(1 / 3)),
        "wind_share_p50": float(pre["wind_share"].quantile(0.50)),
        "wind_share_p67": float(pre["wind_share"].quantile(2 / 3)),
    }
    H["wind_fc_day"] = day.map(fd["wind_fc"]).to_numpy()
    H["wind_share_day"] = day.map(fd["wind_share"]).to_numpy()
    H["wind_fc_h"] = F["wind_fc"].reindex(H.index).to_numpy()
    H["load_fc_h"] = F["load_fc"].reindex(H.index).to_numpy()
    H["solar_fc_h"] = F["solar_fc"].reindex(H.index).to_numpy()

    return recs, H, q_meta


def reclear_book(recs, book_fn):
    """Run book_fn(j, r) -> list[(side, price, mw)] and clear on live curves."""
    n_vec = np.zeros(len(recs))
    pb_vec = np.zeros(len(recs))
    rs.WEAK_S = 13.0
    for j, r in enumerate(recs):
        bk = book_fn(j, r)
        if not bk:
            continue
        _, pb, fb = clear_book(r["p"], r["S"], r["D"], bk)
        n_vec[j] = float(sum(f if o[0] == "buy" else -f for o, f in zip(bk, fb)))
        pb_vec[j] = float(pb)
    return n_vec, pb_vec


def standard_book_fn(s_vec, cap_vec, active_mask=None):
    """Return book_fn using live rs.ladder with per-hour s and cap."""
    s_arr = np.asarray(s_vec, float)
    if np.isscalar(cap_vec):
        cap_arr = np.full(len(s_arr), float(cap_vec))
    else:
        cap_arr = np.asarray(cap_vec, float)
    mask = None if active_mask is None else np.asarray(active_mask, bool)

    def _fn(j, r):
        if mask is not None and not mask[j]:
            return []
        s = float(s_arr[j])
        cap = float(cap_arr[j])
        if not np.isfinite(s) or s == 0.0 or cap <= 0.0:
            return []
        return rs.ladder(s, float(r["d"]), cap, 10, LO, HI)

    return _fn


def pnl_hourly(H, n_vec, pb_vec, k=0.0195, gamma=0.0):
    real = H["real"].to_numpy()
    na = H["net_act"].to_numpy()
    s_base = H["s_final"].to_numpy()
    return n_vec * (real - k * (n_vec - na) - gamma * s_base - pb_vec)


def hac_t(x, L=None):
    x = np.asarray(x, float)
    n = len(x)
    if n < 3:
        return np.nan
    L = L if L is not None else int(np.floor(4 * (n / 100.0) ** (2.0 / 9.0)))
    m = x.mean()
    e = x - m
    g0 = float(e @ e) / n
    v = g0 + 2.0 * sum((1.0 - l / (L + 1.0)) * float(e[l:] @ e[:-l]) / n for l in range(1, L + 1))
    return float(m / np.sqrt(v / n)) if v > 0 else np.nan


def daily_stats(dh_series: pd.Series):
    """dh_series indexed by UTC timestamp -> paired daily Δ stats."""
    d = dh_series.groupby(dh_series.index.floor("D")).sum()
    n = len(d)
    mean = float(d.mean())
    tot = float(d.sum())
    t = hac_t(d.to_numpy())
    ex5 = float(d.drop(d.nlargest(5).index).sum())
    ex5_mean = float(d.drop(d.nlargest(5).index).mean())
    pos_all = float((d > 0).mean())
    nz = d[d.abs() > 1e-6]
    pos_nz = float((nz > 0).mean()) if len(nz) else np.nan
    blk = {}
    same = 0
    for nm, a, b in BLOCKS:
        x = d[(d.index >= pd.Timestamp(a, tz="UTC")) & (d.index < pd.Timestamp(b, tz="UTC"))]
        bm = float(x.mean()) if len(x) else np.nan
        blk[nm] = bm
        if np.isfinite(bm) and mean != 0 and np.sign(bm) == np.sign(mean):
            same += 1
    return dict(
        n=n, mean=mean, t=t, tot=tot, ex5=ex5, ex5_mean=ex5_mean,
        pos_all=pos_all, pos_nz=pos_nz, nz_days=len(nz),
        bAO=blk["Aug-Oct"], bNJ=blk["Nov-Jan"], bFA=blk["Feb-Apr"],
        same_sign=same,
    )


def fmt_row(name, st):
    return (
        f"| {name} | {st['mean']:+,.0f} | {st['t']:+.2f} | {st['tot']/1e3:+,.0f}k | "
        f"{st['ex5']/1e3:+,.0f}k | {st['pos_all']:.2f} ({st['pos_nz']:.2f} on {st['nz_days']}d) | "
        f"{st['bAO']:+,.0f} / {st['bNJ']:+,.0f} / {st['bFA']:+,.0f} | {st['same_sign']}/3 |"
    )


if __name__ == "__main__":
    recs, H, qm = load_data()
    print(f"Loaded {len(recs)} hours, {H.day.nunique()} days ({H.day.min()}..{H.day.max()})")
    print("Pre-R2 wind quantiles:", {k: round(v, 3) for k, v in qm.items()})
    for cap in (60.0, 180.0):
        n, pb = reclear_book(recs, standard_book_fn(H["s_final"], cap))
        for k in KS:
            p = pd.Series(pnl_hourly(H, n, pb, k=k, gamma=0.0), index=H.index)
            st = daily_stats(p)
            print(f"Baseline cap={cap:g} K={k}: {st['mean']:+,.0f} €/d (t={st['t']:+.2f}, tot={st['tot']/1e3:+,.0f}k, blocks {st['bAO']:+,.0f}/{st['bNJ']:+,.0f}/{st['bFA']:+,.0f})")
