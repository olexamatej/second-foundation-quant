"""A2b: LightGBM stacked on our walk-forward v2rb Ŝ (Ŝ as a feature + gate features), monthly walk-forward on history.
Live: model trained on history only (history Ŝ from wf file), applied to logged live Ŝ. Same proxy PnL as a2.py."""
import warnings; warnings.filterwarnings("ignore")
import sys; from pathlib import Path
sys.argv = [sys.argv[0]]
src = Path(__file__).with_name("a2.py").read_text().replace("\nmain()\n", "\n")
exec(compile(src, str(Path(__file__).with_name("a2.py")), "exec"))
h = core.history_frame()
keep = ["spread_eur_mwh", "day_ahead_price_eur_mwh", "solar_installed_mw", "wind_installed_mw", "thermal_announced_mw"] + [f"{k}_{p}" for k in TECH for p in P]
allf = pd.concat([h[keep], live_frame()[keep]]).sort_index(); allf = allf[~allf.index.duplicated(keep="last")].asfreq("h")
X = feats(allf); y = allf["spread_eur_mwh"].astype(float)
w = pd.read_parquet(ROOT / "research/spring_check/wf_v2rb_feeds.parquet").set_index("delivery_utc")["s_hat"]
lg = {}
for l in Path("/tmp/sflevel/v2rb_shat.jsonl").read_text().splitlines():
    try: r = json.loads(l); lg[pd.Timestamp(r["delivery_utc"]).tz_convert("UTC")] = r["s_hat"]
    except Exception: pass
base = pd.concat([w.dropna(), pd.Series(lg).sort_index()]); base = base[~base.index.duplicated(keep="last")]
X["shat"] = base.reindex(X.index)
ok = X["shat"].notna()
is_live = X.index >= pd.Timestamp("2025-01-01", tz="UTC")
pred = pd.Series(np.nan, index=X.index)
for m0 in pd.date_range("2023-07-01", "2024-12-01", freq="MS", tz="UTC"):
    tr = ok & (X.index < m0 - pd.Timedelta(hours=12)) & ~is_live
    te = ok & (X.index >= m0) & (X.index < m0 + pd.offsets.MonthBegin(1))
    pred[te] = fit(X[tr], y[tr].to_numpy()).predict(X[te])
mh = fit(X[ok & ~is_live], y[ok & ~is_live].to_numpy()); te = ok & is_live
pred[te] = mh.predict(X[te])
for span, sel in (("history", ~is_live), ("live hist-only", is_live)):
    ix = pred[sel].dropna().index.intersection(y.dropna().index); b = base[ix]; yy = y[ix]
    if span == "history": ix = ix[ix >= pd.Timestamp("2023-07-01", tz="UTC")]; b = base[ix]; yy = y[ix]
    D0 = daily(b, yy)
    print(f"== {span}: base {D0.sum()/1e3:+.0f} k€, sign hit base {(np.sign(b)==np.sign(yy)).mean():.3f} stack {(np.sign(pred[ix])==np.sign(yy)).mean():.3f}")
    for name, S in (("stack", pred[ix]), ("blend 50/50", 0.5 * b + 0.5 * pred[ix])):
        d = daily(S, yy) - D0; print(f"  {name:12s} {stats(d)}")
        if span != "history": print(f"  {'':12s} 60MW 07-31+ {stats(d[d.index >= pd.Timestamp('2025-07-31', tz='UTC')])}")
