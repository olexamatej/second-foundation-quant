"""A2: a different model class. LightGBM on gate-known features -> hourly spread, vs our v2rb Ŝ.

Gate legality: features for day D use only outlook columns for D (forecasters, installed, thermal notice) plus
spreads/DA for hours with delivery < D-1 11:00 UTC. DA price of D is NOT used (not known at gate).
History base Ŝ = research/spring_check/wf_v2rb_feeds.parquet (walk-forward v2rb). Live base = logged live Ŝ.
Live features from the cached round data in /tmp/sfrefit (no fuel/revision feeds there, so A2 does not use them).
PnL proxy as sf60_level/sf60_refit: q = sgn*min(60,|S|/0.039), pnl = q*y - 0.02 q^2.
Run: uv run --no-project --with lightgbm --with pandas --with pyarrow python -I research/sf60_a2/a2.py
"""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd, lightgbm as lgb

ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT))
from bot import _v2_core as core  # noqa: E402

CAP, KREAL, K = 60.0, 0.0195, 0.02
TECH = ("solar", "wind", "load")
P = ("forecaster_1", "forecaster_2", "forecaster_3", "forecaster_4")


def live_frame(src=Path("/tmp/sfrefit")):
    rows = {}
    for f in sorted(src.glob("rd_*.json")):
        d = json.loads(f.read_text())
        m = {r["delivery_start"][:19]: r for r in d["market"]}
        for r in d["outlook"]:
            k = r["delivery_utc"][:19]
            x = {c: v for c, v in r.items() if c not in ("delivery_start", "delivery_end", "delivery_utc")}
            mm = m.get(k, {})
            if mm.get("realised_available"):
                x.update(spread_eur_mwh=mm["spread_eur_mwh"], day_ahead_price_eur_mwh=mm["day_ahead_price_eur_mwh"])
            rows[pd.Timestamp(k, tz="UTC")] = x
    return pd.DataFrame.from_dict(rows, orient="index").sort_index()


def feats(g):
    """g: hourly frame indexed by delivery_utc (continuous). Returns gate-legal features."""
    t = g.index; X = pd.DataFrame(index=t)
    X["hour"] = t.hour; X["month"] = t.month; X["dow"] = t.dayofweek
    mean = {}
    for k in TECH:
        c = g[[f"{k}_{p}" for p in P]].astype(float)
        mean[k] = c.mean(1); X[f"{k}_mean"] = mean[k] / 1000; X[f"{k}_disp"] = c.std(1) / 1000
        X[f"{k}_rng"] = (c.max(1) - c.min(1)) / 1000
    X["solar_cf"] = mean["solar"] / g["solar_installed_mw"]; X["wind_cf"] = mean["wind"] / g["wind_installed_mw"]
    rl = mean["load"] - mean["solar"] - mean["wind"]
    X["rl"] = rl / 1000; X["margin"] = (g["thermal_announced_mw"] - rl) / 1000
    X["thermal"] = g["thermal_announced_mw"] / 1000
    # forecast "revision" proxy: change of residual-load forecast vs same hour previous day (outlook known)
    X["rl_d1"] = X["rl"] - X["rl"].shift(24)
    X["margin_d1"] = X["margin"] - X["margin"].shift(24)
    # lagged market: hour h of day D -> realised at D-1 hour h known only if h <= 10; use D-2 for all hours
    s = g["spread_eur_mwh"].astype(float); da = g["day_ahead_price_eur_mwh"].astype(float)
    X["s_d2"] = s.shift(48)
    X["s_d2_7mean"] = sum(s.shift(24 * k) for k in range(2, 9)) / 7
    X["da_d2"] = da.shift(48); X["da_d2_dev"] = da.shift(48) - sum(da.shift(24 * k) for k in range(2, 9)) / 7
    day = t.floor("D")
    # D-1 hours 0..10 (known at gate): mean spread and DA
    dm = s[t.hour <= 10].groupby(s[t.hour <= 10].index.floor("D")).mean()
    dd = da[t.hour <= 10].groupby(da[t.hour <= 10].index.floor("D")).mean()
    X["s_d1_morn"] = (day - pd.Timedelta(days=1)).map(dm).to_numpy()
    X["da_d1_morn"] = (day - pd.Timedelta(days=1)).map(dd).to_numpy()
    # D-2 full-day mean spread
    dall = s.groupby(s.index.floor("D")).mean()
    X["s_d2_day"] = (day - pd.Timedelta(days=2)).map(dall).to_numpy()
    return X.astype(float)


PARAMS = dict(objective="huber", alpha=30.0, learning_rate=0.03, num_leaves=15, min_data_in_leaf=200,
              feature_fraction=0.7, bagging_fraction=0.8, bagging_freq=1, lambda_l2=10.0, verbose=-1, seed=7)


def fit(X, y):
    ok = np.isfinite(y)
    return lgb.train(PARAMS, lgb.Dataset(X[ok], np.clip(y[ok], -150, 150)), num_boost_round=300)


def pnl(S, y):
    q = np.sign(S) * np.minimum(CAP, np.abs(S) / (2 * KREAL))
    return q * y - K * q * q


def stats(d):
    d = d.dropna(); t = d.mean() / (d.std(ddof=1) / np.sqrt(len(d)))
    return f"n {len(d):3d}  Δ {d.sum()/1e3:+8.0f} k€  t {t:+.2f}  ex-top5 {d.sort_values().iloc[:-5].sum()/1e3:+8.0f}"


def daily(S, y):
    p = pd.Series(pnl(S.to_numpy(), y.reindex(S.index).to_numpy()), index=S.index).dropna()
    return p.groupby(p.index.floor("D")).sum()


def main():
    h = core.history_frame()
    keep = ["spread_eur_mwh", "day_ahead_price_eur_mwh", "solar_installed_mw", "wind_installed_mw",
            "thermal_announced_mw"] + [f"{k}_{p}" for k in TECH for p in P]
    lv = live_frame()
    allf = pd.concat([h[keep], lv[keep]]).sort_index(); allf = allf[~allf.index.duplicated(keep="last")]
    allf = allf.asfreq("h")
    X = feats(allf); y = allf["spread_eur_mwh"].astype(float)
    is_live = X.index >= pd.Timestamp("2025-01-01", tz="UTC")
    print("features", list(X.columns))
    # ---- history walk-forward, monthly refit, training data < month start - 12h (gate-legal, conservative)
    pred = pd.Series(np.nan, index=X.index)
    months = pd.date_range("2023-07-01", "2024-12-01", freq="MS", tz="UTC")
    for m0 in months:
        tr = (X.index < m0 - pd.Timedelta(hours=12)) & ~is_live
        te = (X.index >= m0) & (X.index < m0 + pd.offsets.MonthBegin(1))
        mdl = fit(X[tr], y[tr].to_numpy()); pred[te] = mdl.predict(X[te])
    # ---- live: monthly expanding (history + live rows before month start - 12h) and history-only
    mh = fit(X[~is_live], y[~is_live].to_numpy())
    pred_ho = pd.Series(mh.predict(X[is_live]), index=X.index[is_live])
    for m0 in pd.date_range("2025-01-01", "2025-10-01", freq="MS", tz="UTC"):
        tr = X.index < m0 - pd.Timedelta(hours=12)
        te = (X.index >= m0) & (X.index < m0 + pd.offsets.MonthBegin(1))
        if te.sum(): pred[te] = fit(X[tr], y[tr].to_numpy()).predict(X[te])
    imp = pd.Series(mh.feature_importance("gain"), index=X.columns).sort_values(ascending=False)
    print("importance (gain, hist model):", " ".join(f"{k}:{v/imp.sum():.2f}" for k, v in imp.head(10).items()))

    # ---- base Ŝ
    w = pd.read_parquet(ROOT / "research/spring_check/wf_v2rb_feeds.parquet").set_index("delivery_utc")
    bh = w["s_hat"][(w.index >= "2023-07-01") & (w.index < "2025-01-01")].dropna()
    lg = {}
    for l in Path("/tmp/sflevel/v2rb_shat.jsonl").read_text().splitlines():
        try: r = json.loads(l); lg[pd.Timestamp(r["delivery_utc"]).tz_convert("UTC")] = r["s_hat"]
        except Exception: pass
    bl = pd.Series(lg).sort_index(); bl = bl[bl.index <= y.dropna().index.max()]

    out = []
    for span, base, a2 in (("history 2023-07..2024-12", bh, pred), ("live(logged Ŝ) expanding", bl, pred),
                           ("live(logged Ŝ) hist-only", bl, pred_ho)):
        ix = base.index.intersection(a2.dropna().index).intersection(y.dropna().index)
        b, a = base[ix], a2[ix]; yy = y[ix]
        corr = np.corrcoef(b, a)[0, 1]; sgn = (np.sign(a) == np.sign(yy)).mean(); sgnb = (np.sign(b) == np.sign(yy)).mean()
        sc = b.std() / a.std()
        print(f"\n== {span}: corr(base,a2) {corr:.2f}  hourly sign hit base {sgnb:.3f} a2 {sgn:.3f}  sd base {b.std():.1f} a2 {a.std():.1f}")
        D0 = daily(b, yy)
        print(f"  base total {D0.sum()/1e3:+.0f} k€")
        for name, S in (("a2 raw", a), ("a2 sd-matched", a * sc), ("blend 50/50", 0.5 * b + 0.5 * a * sc),
                        ("blend 50/50 raw", 0.5 * b + 0.5 * a)):
            d = daily(S, yy) - D0
            print(f"  {name:16s} {stats(d)}")
            out.append(dict(span=span, arm=name, delta_k=d.sum() / 1e3))
            if span.startswith("live"):
                late = d[d.index >= pd.Timestamp("2025-07-31", tz="UTC")]
                print(f"  {'':16s}  60MW 07-31+: {stats(late)}")
    pd.DataFrame(out).to_csv(Path(__file__).with_name("results.csv"), index=False)


main()
