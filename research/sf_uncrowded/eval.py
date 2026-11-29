"""sf_uncrowded: component reweighting of Ŝ' toward the parts the crowd does not trade. Research only.

Ŝ_new = a·sstr + b·rest + c·ov + d·drift + e·th, with the model parts frozen (sstr / rest / ov from the frozen v2r fit,
drift = v2rb shift on the live Ŝ_v2r history, th = thermal_merit, live only). Base (1,1,1,1,1) = the live Ŝ'.

PRE-DECLARED variants (8, fixed before any result was looked at):
  V1 cons50   (1, .5, .5, .5, 1)  shrink every consensus part (rest, lag1 overlay, drift) to half
  V2 strth    (1, 0, 0, 0, 1)     keep only the structural part + thermal
  V3 str150   (1.5, 1, 1, 1, 1)   structural part ×1.5
  V4 nodrift  (1, 1, 1, 0, 1)     drop the drift shift (small tweak)
  V5 th2      (1, 1, 1, 1, 2)     thermal ×2 (history-blind: archive has no thermal term)
  V6 wfS      walk-forward ridge toward 1 on the traded spread
  V7 wfF      walk-forward ridge toward 1 on the crowd-cleaned target fund = spread + 0.029·net (crowd variant)
  V8 fixF     one ridge toward 1 on fund over the 60 MW net window 2025-07-31..2026-01-27, frozen everywhere
Ridge: w = argmin Σ(y − Xw)² + Σ_j λ_j (w_j − 1)², λ_j = α·n·max(var x_j, 1), α = 1, X = the 5 parts, no intercept,
fitted on hours 06-23 only (the traded hours), w clipped to [0, 2]. WF: days D−2−120..D−2 (gate-legal: settled
outcomes only). wfF target: spread before 2025-05-16 (hist has no teams; Jan–May 2025 net not decoded), fund where
decoded net exists (05-16..01-27), rows after 01-27 have no target and drop out (window = last 120 days with target).
Decoded net for day ≤ D−2 comes from curves published by the D−1 gate.

Scoring, Δ = variant − base, paired daily:
  live proxy: q = sgn·min(60, |Ŝ|/0.039), pnl = q·spread − 0.02q², hours 00-05 UTC flat (live book NIGHT_OFF).
  history: 550-day gate engine (DA-curve re-clear + realised self-impact 0.0195), ladder strategy_v2rs.ladder
  (v2rs + H13), limits off rec d_hat+shift, 60 MW, 10 orders; hours 00-05 flat. Base without night-off reproduces
  sf_r3 'on' (8259.2k) as a sanity check.
Windows: L1 25-01..03, L2 25-04..07-30, L3 07-31..10-31, L4 11-01..02-27, L5 26-03-01..04-28 (newest, cleanest OOS).
Usage: eval.py   (needs /tmp/sfcs/{arch,live}.parquet from sf_conf_size/features.py and /tmp/sfun/live_ext.parquet)
"""
import sys
from multiprocessing import Pool
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT, ROOT / "research/sf60_refit2", ROOT / "research/sf_conf_size"):
    sys.path.insert(0, str(p))
from bot import backtest as bk, strategy_v2rs as rs, strategy_v2 as v2
from bot._v1_backtest import load_curves
from bot._v2_backtest import clear_book
import livedata as ld
from table import build

OUT = Path(__file__).with_name("out")
OUT.mkdir(exist_ok=True)
KC = 0.029
COMP = ["sstr", "rest", "ov", "drift", "th"]
NIGHT = 6
FIXED = {"V1 cons50": (1, .5, .5, .5, 1), "V2 strth": (1, 0, 0, 0, 1), "V3 str150": (1.5, 1, 1, 1, 1),
         "V4 nodrift": (1, 1, 1, 0, 1), "V5 th2": (1, 1, 1, 1, 2)}
WF_DAYS, ALPHA = 120, 1.0
ts = lambda a: pd.Timestamp(a, tz="UTC")


def panel():
    lsp = ld.live_spreads().set_index("delivery_utc").spread
    hsp = bk.load_prices(bk.newest_archive(bk.DEFAULT_HISTORY)).set_index("delivery_utc").spread.dropna()
    L = pd.concat([pd.read_parquet("/tmp/sfcs/live.parquet"), pd.read_parquet("/tmp/sfun/live_ext.parquet")])
    L = L[~L.index.duplicated()].sort_index()
    P = pd.concat([build(pd.read_parquet("/tmp/sfcs/arch.parquet"), hsp, "hist"), build(L, lsp, "live")])
    P = P[P.spread.notna()]
    full = P.groupby("day").spread.count(); P = P[P.day.isin(full[full == 24].index)].copy()
    assert np.allclose(P[COMP].sum(axis=1), P.S), "components do not add up to Ŝ'"
    cr = pd.read_parquet(ROOT / "research/sf_r4_cr/out/hours.parquet")
    cr.index = pd.to_datetime(cr.day).dt.tz_localize("UTC") + pd.to_timedelta(cr.hour, "h")
    P["net"] = cr.net.reindex(P.index)
    P["fund"] = np.where(P.index < ts("2025-05-16"), P.spread, P.spread + KC * P.net)  # NaN after 01-27
    P["win"] = np.select([P.index < ts("2025-01-01"), P.index < ts("2025-04-01"), P.index < ts("2025-07-31"),
                          P.index < ts("2025-11-01"), P.index < ts("2026-03-01")], ["hist", "L1", "L2", "L3", "L4"], "L5")
    return P


def ridge(XtX, Xty, n, var):
    lam = ALPHA * n * np.maximum(var, 1.0)
    return np.clip(np.linalg.solve(XtX + np.diag(lam), Xty + lam), 0, 2)


def wf(P, target):
    """Per-day weights from days D−2−WF_DAYS..D−2 with a target (traded hours only)."""
    T = P[(P.hour >= NIGHT) & P[target].notna()]
    X, y = T[COMP].to_numpy(), T[target].to_numpy()
    g = T.day.to_numpy()
    days = np.array(sorted(T.day.unique()))
    S = {d: (X[g == d].T @ X[g == d], X[g == d].T @ y[g == d], (g == d).sum(), (X[g == d] ** 2).sum(0), X[g == d].sum(0)) for d in days}
    W = {}
    for d in sorted(P.day.unique()):
        past = days[days <= d - pd.Timedelta(days=2)][-WF_DAYS:]
        if len(past) < 60:
            W[d] = np.ones(5); continue
        XtX = sum(S[k][0] for k in past); Xty = sum(S[k][1] for k in past); n = sum(S[k][2] for k in past)
        var = sum(S[k][3] for k in past) / n - (sum(S[k][4] for k in past) / n) ** 2
        W[d] = ridge(XtX, Xty, n, var)
    return pd.DataFrame(W, index=COMP).T


def fixed_fund(P):
    T = P[(P.hour >= NIGHT) & P.net.notna() & (P.index >= ts("2025-07-31"))]
    X, y = T[COMP].to_numpy(), T.fund.to_numpy()
    return ridge(X.T @ X, X.T @ y, len(T), X.var(0))


def st(d):
    d = d.dropna(); n = len(d)
    t = d.mean() / (d.std() / np.sqrt(n)) if n > 2 and d.std() > 0 else np.nan
    return {"n": n, "Δk": d.sum() / 1e3, "€/d": d.mean(), "t": t, "ex5k": d.sort_values().iloc[:-5].sum() / 1e3 if n > 5 else np.nan}


def proxy(P, S):
    q = np.sign(S) * np.minimum(60, np.abs(S) / 0.039) * (P.hour >= NIGHT)
    return pd.Series((q * P.spread - 0.02 * q * q).to_numpy(), index=P.index).groupby(P.day).sum()


_G = {}


def _init():
    archive = bk.newest_archive(bk.DEFAULT_HISTORY)
    rec = pd.concat([pd.read_parquet(f) for f in sorted(ROOT.glob("runs/research/sizing/rec_*.parquet"))]).drop_duplicates("delivery_utc").set_index("delivery_utc")
    H = pd.read_parquet(OUT / "hist_S.parquet")
    ix = H.index.intersection(rec.index)
    cv = load_curves(archive)
    _G.update(px=bk.load_prices(archive).set_index("delivery_utc"), ix=ix, cv={t: cv[t] for t in ix if t in cv},
              DL=(rec.d_hat + rec["shift"]).reindex(ix), H=H)


def engine(arg):
    name, night = arg
    px, ix, cv, DL, S = _G["px"], _G["ix"], _G["cv"], _G["DL"], _G["H"][name]
    out = {}
    for t in ix:
        c = cv.get(t)
        if c is None or not np.isfinite(px.at[t, "realised"]):
            continue
        if night and t.hour < NIGHT:
            out[t] = 0.0; continue
        ob = rs.ladder(float(S[t]), float(DL[t]), 60.0, 10, -500.0, 4000.0)
        if not ob:
            out[t] = 0.0; continue
        base, p, fills = clear_book(*c, ob)
        net = sum(f if sd == "buy" else -f for (sd, _, _), f in zip(ob, fills))
        out[t] = net * (px.at[t, "realised"] - 0.0195 * net - (px.at[t, "da"] + (p - base)))
    s = pd.Series(out)
    return (name, night), s.groupby(s.index.floor("D")).sum()


if __name__ == "__main__":
    pd.set_option("display.width", 300); pd.set_option("display.max_columns", 40)
    P = panel()
    print("panel days", P.day.nunique(), P.groupby("win").day.nunique().to_dict(), "last", P.index.max())
    Wt = {k: pd.DataFrame([w] * P.day.nunique(), index=sorted(P.day.unique()), columns=COMP) for k, w in FIXED.items()}
    Wt["V6 wfS"] = wf(P, "spread")
    Wt["V7 wfF"] = wf(P, "fund")
    wF = fixed_fund(P)
    Wt["V8 fixF"] = pd.DataFrame([wF] * P.day.nunique(), index=sorted(P.day.unique()), columns=COMP)
    print("V8 fixF weights (fund ridge 07-31..01-27):", dict(zip(COMP, wF.round(3))))
    # unshrunk OLS on fund / spread for reference (what the data says before the ridge prior)
    for lab, sel, y in [("60MW net window fund", (P.hour >= NIGHT) & P.net.notna() & (P.index >= ts("2025-07-31")), "fund"),
                        ("60MW net window spread", (P.hour >= NIGHT) & P.net.notna() & (P.index >= ts("2025-07-31")), "spread"),
                        ("hist spread", (P.hour >= NIGHT) & (P.win == "hist"), "spread"),
                        ("L1L2 spread", (P.hour >= NIGHT) & P.win.isin(["L1", "L2"]), "spread"),
                        ("L5 spread", (P.hour >= NIGHT) & (P.win == "L5"), "spread")]:
        X = P.loc[sel, COMP]; X = X.loc[:, X.std() > 0]
        b = np.linalg.lstsq(X.to_numpy(), P.loc[sel, y].to_numpy(), rcond=None)[0]
        print(f"  OLS {lab:24s} n {sel.sum():6d}", dict(zip(X.columns, b.round(2))))
    for k in ("V6 wfS", "V7 wfF"):
        w = Wt[k].join(P.groupby("day").win.first())
        print(f"{k} mean weights by window:\n", w.groupby("win")[COMP].mean().round(2).to_string())
    SV = {"base": P.S}
    for k, w in Wt.items():
        SV[k] = (P[COMP] * w.reindex(P.day).to_numpy()).sum(axis=1)
    pd.DataFrame(SV).to_parquet(OUT / "S_all.parquet")
    pd.DataFrame(SV)[P.win == "hist"].to_parquet(OUT / "hist_S.parquet")
    names = list(Wt)
    with Pool(8, initializer=_init) as pool:
        E = dict(pool.map(engine, [("base", False), ("base", True)] + [(k, True) for k in names]))
    print("hist engine base (no night-off) k %.1f  (sf_r3 'on' 8259.2)  | base night-off k %.1f" % (
        E[("base", False)].sum() / 1e3, E[("base", True)].sum() / 1e3))
    live = P.win != "hist"
    LP = {k: proxy(P[live], v[live]) for k, v in SV.items()}
    HP = {k: proxy(P[~live], v[~live]) for k, v in SV.items()}
    dwin = P.groupby("day").win.first()
    print("live proxy base k/d by window:", {w: round(LP["base"][dwin.reindex(LP["base"].index) == w].mean() / 1e3, 2) for w in ["L1", "L2", "L3", "L4", "L5"]})
    rows = []
    for k in names:
        dh = E[(k, True)] - E[("base", True)]; h = st(dh)
        dl = LP[k] - LP["base"]; lw = dwin.reindex(dl.index)
        l = st(dl)
        r = {"cand": k, "hist Δk": h["Δk"], "hist t": h["t"], "hist ex5k": h["ex5k"], "histproxy t": st(HP[k] - HP["base"])["t"],
             "live Δk": l["Δk"], "live t": l["t"], "live ex5k": l["ex5k"]}
        for w in ["L1", "L2", "L3", "L4", "L5"]:
            x = st(dl[lw == w]); r[f"{w} €/d"] = x["€/d"]; r[f"{w} t"] = x["t"]
        x = st(dl[lw.isin(["L3", "L4", "L5"])]); r["07-31+ Δk"] = x["Δk"]; r["07-31+ t"] = x["t"]
        r["z"] = (h["t"] + l["t"]) / np.sqrt(2)
        r["TierA"] = bool(h["t"] >= 2 and l["Δk"] >= 0 and h["ex5k"] > 0)
        worst = min(r[f"{w} €/d"] for w in ["L1", "L2", "L3", "L4", "L5"])
        r["worst €/d"] = worst
        r["TierB"] = bool(np.sign(h["t"]) == np.sign(l["t"]) and r["z"] >= 2 and worst > -2000)
        rows.append(r)
    T = pd.DataFrame(rows)
    T.to_csv(OUT.parent / "results.csv", index=False)
    print("\nΔ = variant − live Ŝ' (both night-off). hist = 550 d engine (H13 ladder); live = proxy 2025-01..2026-04-28.")
    print(T.round(2).to_string(index=False))
    # hist sub-windows (catastrophic check on the engine)
    hs = pd.DataFrame({k: E[(k, True)] - E[("base", True)] for k in names})
    hw = np.select([hs.index < ts("2024-01-01"), hs.index < ts("2024-07-01")], ["2023H2", "2024H1"], "2024H2")
    print("\nhist engine Δ €/d by half-year:\n", hs.groupby(hw).mean().round(0).to_string())
