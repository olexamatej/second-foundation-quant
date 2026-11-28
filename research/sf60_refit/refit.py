"""Walk-forward on live 2025: v2r(no extras)+v2rb shift, trained on history only (base) vs history + live rows
known at gate (delivery < D−1 12:00), live rows weighted w (row repetition). Proxy PnL as sf60_level.
Usage: .venv/bin/python -I research/sf60_refit/refit.py /tmp/sfrefit > research/sf60_refit/out.txt"""
import glob, json, sys
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT))
from bot import _v1_core as v1, _v2_core as core, _v2r_core as cr, _v2rb_core as cb
LAM, KREAL, CAP, K = 50.0, 0.0195, 60.0, 0.02
SRC = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/sfrefit")

def live_frame():
    rows = {}
    for f in sorted(SRC.glob("rd_*.json")):
        d = json.loads(f.read_text())
        o = {r["delivery_utc"][:19]: r for r in d["outlook"]}
        m = {r["delivery_start"][:19]: r for r in d["market"]}
        rf = {r["delivery_start"][:19]: r for r in d["realised_fundamentals"]}
        for k, r in o.items():
            x = {c: v for c, v in r.items() if c not in ("delivery_start", "delivery_end", "delivery_utc")}
            mm, ff = m.get(k, {}), rf.get(k, {})
            if mm.get("realised_available") and ff.get("realised_available"):
                x.update(spread_eur_mwh=mm["spread_eur_mwh"], day_ahead_price_eur_mwh=mm["day_ahead_price_eur_mwh"],
                         realised_price_eur_mwh=mm["settlement_price_eur_mwh"],
                         **{c: ff[c] for c in ("solar_mw", "wind_mw", "demand_mw", "thermal_available_mw")})
            rows[pd.Timestamp(k, tz="UTC")] = x
    return pd.DataFrame.from_dict(rows, orient="index").sort_index()

def arrays(g):
    g = g.reset_index().rename(columns={"index": "delivery_utc"})
    days = g["delivery_utc"].dt.floor("D")
    sp = pd.DataFrame({"delivery_utc": g["delivery_utc"], "spread": g["spread_eur_mwh"]})
    g = g.merge(v1.recent_spreads(sp, days), on="delivery_utc", how="left")
    F = v1.features(g, v1.providers(g.columns)).to_numpy()
    I = core.imbalance_features(g, ()).to_numpy()
    E = np.column_stack([(g[a] - g[b]).to_numpy() / 1000.0 for a, b in core.TARGETS.values()]) if "solar_da" in g else None
    L = cr.lag1_features(sp, days).set_index("delivery_utc").reindex(pd.DatetimeIndex(g["delivery_utc"]))["recent_y12"].to_numpy()
    return g, F, I, E, L

def fit(F, I, E, s, L, wt):
    rep = np.repeat(np.arange(len(s)), wt)
    F, I, E, s, L = F[rep], I[rep], E[rep], s[rep], L[rep]
    imb = [v1.ridge_fit(I, E[:, k], LAM) for k in range(E.shape[1])]
    c, *_ = np.linalg.lstsq(np.column_stack([np.ones(len(E)), E]), s, rcond=None)
    ss = c[0] + sum(c[k + 1] * v1.ridge_predict(m, I) for k, m in enumerate(imb))
    fin = v1.ridge_fit(np.column_stack([F, ss]), s, LAM)
    ok = np.isfinite(L); s0 = v1.ridge_predict(fin, np.column_stack([F, ss]))
    gam, *_ = np.linalg.lstsq(np.column_stack([np.ones(ok.sum()), L[ok]]), (s - s0)[ok], rcond=None)
    return imb, c, fin, gam

def pred(m, F, I, L):
    imb, c, fin, gam = m
    ss = c[0] + sum(c[k + 1] * v1.ridge_predict(mm, I) for k, mm in enumerate(imb))
    return v1.ridge_predict(fin, np.column_stack([F, ss])) + gam[0] + gam[1] * L

def main():
    h = core.history_frame()
    keep = [c for c in h.columns if c in set(live_frame().columns) | {"spread_eur_mwh"}]
    lv = core.with_da_view(live_frame())
    h = core.with_da_view(h[[c for c in keep if c not in ("solar_da", "wind_da", "load_da")]])
    allf = pd.concat([h, lv[h.columns.intersection(lv.columns)]]).sort_index()
    allf = allf[~allf.index.duplicated(keep="last")]
    g, F, I, E, L = arrays(allf)
    t = g["delivery_utc"]; s = g["spread_eur_mwh"].to_numpy(float)
    fin_ok = np.isfinite(F).all(1) & np.isfinite(I).all(1) & np.isfinite(E).all(1) & np.isfinite(s)
    is_live = (t >= pd.Timestamp("2025-01-01", tz="UTC")).to_numpy()
    hist_tr = fin_ok & ~is_live
    print("hist train rows", hist_tr.sum(), "live rows finite", (fin_ok & is_live).sum(), "live max", t[fin_ok & is_live].max())
    base_m = fit(F[hist_tr], I[hist_tr], E[hist_tr], s[hist_tr], L[hist_tr], np.ones(hist_tr.sum(), int))
    pred_ok = is_live & np.isfinite(F).all(1) & np.isfinite(I).all(1) & np.isfinite(L)
    days = sorted(t[pred_ok].dt.floor("D").unique())
    out = {"base": pd.Series(pred(base_m, F[pred_ok], I[pred_ok], L[pred_ok]), index=pd.DatetimeIndex(t[pred_ok]))}
    for w in (1, 3):
        res = []
        for d in days:
            gate = d - pd.Timedelta(hours=12)
            tr = fin_ok & (t < gate).to_numpy()
            wt = np.where(is_live[tr], w, 1)
            m = fit(F[tr], I[tr], E[tr], s[tr], L[tr], wt)
            ix = pred_ok & (t.dt.floor("D") == d).to_numpy()
            res.append(pd.Series(pred(m, F[ix], I[ix], L[ix]), index=pd.DatetimeIndex(t[ix])))
        out[f"w{w}"] = pd.concat(res)
    # v2rb drift shift per arm on its own Ŝ, then proxy pnl
    sp = pd.DataFrame({"delivery_utc": t[is_live & np.isfinite(s)], "spread": s[is_live & np.isfinite(s)]})
    seed = cb._seed(); seed = seed[seed.index < pd.Timestamp("2025-01-01", tz="UTC")]
    spr = pd.Series(s, index=pd.DatetimeIndex(t))
    daily = {}
    for k, shat in out.items():
        full = pd.concat([seed, shat]).sort_index()
        sh = {d: (cb.shift(sp, full, d, 0.5, 10.0, 5, 15.0) or 0.0) for d in days}
        S = shat + pd.Series(shat.index.floor("D"), index=shat.index).map(sh).to_numpy()
        y = spr.reindex(S.index).to_numpy()
        q = np.sign(S.to_numpy()) * np.minimum(CAP, np.abs(S.to_numpy()) / (2 * KREAL))
        p = pd.Series(q * y - K * q * q, index=S.index)
        daily[k] = p[np.isfinite(y)].groupby(p.index[np.isfinite(y)].floor("D")).sum()
        S.to_frame("s").to_parquet(Path(__file__).with_name(f"shat_{k}.parquet"))
    lg = {}
    for l in (Path("/tmp/sflevel/v2rb_shat.jsonl").read_text().splitlines()):
        try: r = json.loads(l); lg[pd.Timestamp(r["delivery_utc"]).tz_convert("UTC")] = r["s_hat"]
        except Exception: pass
    lg = pd.Series(lg); j = out["base"].reindex(lg.index).dropna()
    print("base(no extras) vs logged live Ŝ_v2r: corr %.3f, n %d" % (np.corrcoef(j, lg[j.index])[0, 1], len(j)))
    D = pd.DataFrame(daily).dropna()
    print("days", len(D), D.index.min().date(), D.index.max().date(), " base total k€ %.0f" % (D.base.sum() / 1e3))
    for k in ("w1", "w3"):
        for name, sel in (("all", D.index >= D.index.min()), ("Jan-Jun", D.index < pd.Timestamp("2025-07-01", tz="UTC")),
                          ("Jul-Sep+", D.index >= pd.Timestamp("2025-07-01", tz="UTC")), ("60MW 07-31+", D.index >= pd.Timestamp("2025-07-31", tz="UTC"))):
            d = (D[k] - D.base)[sel]
            tt = d.mean() / (d.std(ddof=1) / np.sqrt(len(d)))
            print(f"{k:3s} {name:12s} n {len(d):3d}  Δ {d.sum()/1e3:+8.0f} k€  t {tt:+.2f}  ex-top5 {d.sort_values().iloc[:-5].sum()/1e3:+8.0f}")
        mon = (D[k] - D.base).groupby(D.index.strftime("%m")).sum() / 1e3
        print("  months:", " ".join(f"{a}:{b:+.0f}" for a, b in mon.items()))
    D.to_csv(Path(__file__).with_name("daily.csv"))

main()
