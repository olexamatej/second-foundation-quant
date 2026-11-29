"""Walk-forward on live 2025: v2r(no extras)+v2rb shift, trained on history only (base) vs history + live rows
known at gate (delivery < D−1 12:00), live rows weighted w (row repetition). Proxy PnL as sf60_level.
Usage: .venv/bin/python -I research/sf60_refit/refit.py /tmp/sfrefit > research/sf60_refit/out.txt"""
import glob, json, sys
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT))
from bot import _v1_core as v1, _v2_core as core, _v2r_core as cr, _v2rb_core as cb
LAM, KREAL, CAP, K = 50.0, 0.0195, 60.0, 0.02
SRC = Path(sys.argv[1])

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


LOG = Path(sys.argv[2])
TECH = list(core.TARGETS)
def main():
    h = core.history_frame()
    lvraw = live_frame()
    keep = [c for c in h.columns if c in set(lvraw.columns) | {"spread_eur_mwh"}]
    lv = core.with_da_view(lvraw)
    h = core.with_da_view(h[[c for c in keep if c not in ("solar_da", "wind_da", "load_da")]])
    allf = pd.concat([h, lv[h.columns.intersection(lv.columns)]]).sort_index()
    allf = allf[~allf.index.duplicated(keep="last")]
    g, F, I, E, L = arrays(allf)
    t = pd.DatetimeIndex(g["delivery_utc"]); s = g["spread_eur_mwh"].to_numpy(float)
    ok = np.isfinite(F).all(1) & np.isfinite(I).all(1) & np.isfinite(E).all(1) & np.isfinite(s)
    live = t >= pd.Timestamp("2025-01-01", tz="UTC")
    tr = ok & ~live
    imb, c, fin, gam = fit(F[tr], I[tr], E[tr], s[tr], L[tr], np.ones(tr.sum(), int))
    print("c (EUR/MWh per GW):", dict(zip(["c0"] + TECH, np.round(c, 2))))
    print("final ridge weight on s_struct: %.3f" % fin["w"][-1] if isinstance(fin, dict) and "w" in fin else "")
    m = ok & live
    Eh = np.column_stack([v1.ridge_predict(mm, I[m]) for mm in imb]); Er = E[m]
    ss_hat = c[0] + Eh @ c[1:]; ss_real = c[0] + Er @ c[1:]
    S_base = pred((imb, c, fin, gam), F[m], I[m], np.nan_to_num(L[m], nan=np.nanmean(L[tr])))
    lg = {}
    for l in LOG.read_text().splitlines():
        try: r = json.loads(l); lg[pd.Timestamp(r["delivery_utc"]).tz_convert("UTC")] = r["s_hat"]
        except Exception: pass
    lg = pd.Series(lg); lg = lg[~lg.index.duplicated(keep="last")]
    D = pd.DataFrame({"y": s[m], "S_log": lg.reindex(t[m]).to_numpy(), "S_base": S_base,
                      "ss_hat": ss_hat, "ss_real": ss_real}, index=t[m])
    for k, n in enumerate(TECH):
        D[f"eh_{n}"] = Eh[:, k]; D[f"er_{n}"] = Er[:, k]
        D[f"err_{n}"] = c[k + 1] * (Er[:, k] - Eh[:, k])   # EUR contribution of tech imbalance forecast error
    D["map_err"] = D.y - D.ss_real                        # structural mapping residual given perfect imbalances
    D["mon"] = D.index.strftime("%m"); D["hr"] = D.index.hour
    D.to_parquet(Path(__file__).with_name("frame.parquet"))
    pd.set_option("display.width", 250); pd.set_option("display.max_columns", 40)
    cr = lambda a, b: np.corrcoef(a, b)[0, 1] if len(a) > 3 else np.nan
    print("\n(1) imbalance forecast: corr(ê,e) / bias(e−ê) GW / std e, by month")
    rows = []
    for mo, x in D.groupby("mon"):
        r = {"mon": mo, "n": len(x)}
        for n in TECH:
            r[f"{n}_corr"] = cr(x[f"eh_{n}"], x[f"er_{n}"]); r[f"{n}_bias"] = (x[f"er_{n}"] - x[f"eh_{n}"]).mean()
            r[f"{n}_sd"] = x[f"er_{n}"].std()
        rows.append(r)
    print(pd.DataFrame(rows).round(2).to_string(index=False))
    print("\n(2) mapping: corr(c·E_real, y), slope y~ss_real, bias, corr(ss_hat,y); per-month refit of c")
    rows = []
    for mo, x in D.groupby("mon"):
        A = np.column_stack([np.ones(len(x))] + [x[f"er_{n}"] for n in TECH])
        cm, *_ = np.linalg.lstsq(A, x.y, rcond=None)
        sl = np.polyfit(x.ss_real, x.y, 1)[0]
        rows.append({"mon": mo, "corr_real": cr(x.ss_real, x.y), "slope": sl, "bias": (x.y - x.ss_real).mean(),
                     "corr_hat": cr(x.ss_hat, x.y), "R2_refit": 1 - np.var(x.y - A @ cm) / np.var(x.y),
                     **{f"c_{n}": cm[k + 1] for k, n in enumerate(TECH)}, "c0": cm[0], "y_sd": x.y.std()})
    print(pd.DataFrame(rows).round(2).to_string(index=False))
    print("hist c:", np.round(c, 2))
    print("\n(3) Ŝ (logged live v2r) hit / bias / corr by month; base replay alongside")
    rows = []
    for mo, x in D.groupby("mon"):
        z = x.dropna(subset=["S_log"])
        rows.append({"mon": mo, "n_log": len(z), "hit_log": (np.sign(z.S_log) == np.sign(z.y)).mean() if len(z) else np.nan,
                     "corr_log": cr(z.S_log, z.y), "bias_log": (z.y - z.S_log).mean() if len(z) else np.nan,
                     "hit_base": (np.sign(x.S_base) == np.sign(x.y)).mean(), "corr_base": cr(x.S_base, x.y),
                     "bias_base": (x.y - x.S_base).mean(), "hit_sshat": (np.sign(x.ss_hat - x.ss_hat.mean()) == np.sign(x.y - x.y.mean())).mean(),
                     "mean_y": x.y.mean(), "mean_S": z.S_log.mean() if len(z) else np.nan})
    print(pd.DataFrame(rows).round(3).to_string(index=False))
    for lab, x in (("Apr-Jun", D[D.mon.isin(["04", "05", "06"])]), ("Jul-Oct", D[D.mon >= "07"])):
        z = x.dropna(subset=["S_log"])
        hh = z.groupby("hr").apply(lambda q: pd.Series({"hit": (np.sign(q.S_log) == np.sign(q.y)).mean(), "bias": (q.y - q.S_log).mean(),
                                                         "mS": q.S_log.mean(), "my": q.y.mean()}))
        print(f"\nby hour {lab}:\n", hh.round(2).T.to_string())
    print("\n(4) Ŝ error decomposition, Jul–Oct (err = y − Ŝ_log)")
    x = D[(D.mon >= "07")].dropna(subset=["S_log"]).copy(); x["err"] = x.y - x.S_log
    comps = [f"err_{n}" for n in TECH] + ["map_err"]
    print("var share (cov(err,comp)/var err):", {k: round(np.cov(x.err, x[k])[0, 1] / x.err.var(), 3) for k in comps})
    print("corr(err,comp):", {k: round(cr(x.err, x[k]), 3) for k in comps})
    print("std comp:", {k: round(x[k].std(), 1) for k in comps + ["err"]})
    A = np.column_stack([np.ones(len(x))] + [x[k] for k in comps]); b, *_ = np.linalg.lstsq(A, x.err, rcond=None)
    print("OLS err ~ comps:", dict(zip(["1"] + comps, np.round(b, 3))), "R2 %.3f" % (1 - np.var(x.err - A @ b) / np.var(x.err)))
    for k in comps:
        A1 = np.column_stack([np.ones(len(x)), x[k]]); b1, *_ = np.linalg.lstsq(A1, x.err, rcond=None)
        print(f"  univariate R2 {k}: {1 - np.var(x.err - A1 @ b1) / np.var(x.err):.3f}")
    # same for Apr-Jun as reference
    x2 = D[D.mon.isin(["04", "05", "06"])].dropna(subset=["S_log"]).copy(); x2["err"] = x2.y - x2.S_log
    print("Apr–Jun var share:", {k: round(np.cov(x2.err, x2[k])[0, 1] / x2.err.var(), 3) for k in comps})
    # oracle counterfactual: replace each ê with realised e in Ŝ (scaled by final weight approx via regression of S_log on ss_hat)
    for lab, z in (("Apr-Jun", x2), ("Jul-Oct", x)):
        bS = np.polyfit(z.ss_hat, z.S_log, 1)[0]
        for n in TECH:
            S2 = z.S_log + bS * z[f"err_{n}"]
            print(f"  {lab} oracle {n}: hit {(np.sign(S2)==np.sign(z.y)).mean():.3f} vs {(np.sign(z.S_log)==np.sign(z.y)).mean():.3f} (bS {bS:.2f})")
main()
