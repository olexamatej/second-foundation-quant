"""model_prune: pruned centres vs the live U60 book on the latest R3 live data. Pre-registration in README.md.
  curl -sS -A sf-mirror -o /tmp/model_prune/r3_fresh.csv "https://sf.krejzac.cz/api/agent/v1/rounds/r3/analysis?format=csv"
  .venv/bin/python -I research/model_prune/prune.py /tmp/model_prune/r3_fresh.csv > research/model_prune/out_prune.txt
Inputs: the mirror CSV (rt, da, forecasts), runs/live/rhat_mm_raw.jsonl (logged live v2/arch raws), runs/live/pnl.jsonl (the
submitted books and fills), and data/sf_shadow/curves (re-clear). It makes no game-API calls.
"""
import importlib.util, json, sys
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path("/home/dev/projects/personal/second-foundation-quant"); sys.path.insert(0, str(ROOT))
spec = importlib.util.spec_from_file_location("rc", ROOT / "research/rhat_mm_verify/reclear.py")
rc = importlib.util.module_from_spec(spec); spec.loader.exec_module(rc)
import bot.strategy_rhat_mm as rmm
assert (rmm.M_START, rmm.M_END, rmm.N_TRANCHES, rmm.POWER) == (8.0, 44.0, 10, 1.5)
CSV = sys.argv[1] if len(sys.argv) > 1 else "/tmp/model_prune/r3_fresh.csv"
LIVE = "rhatu0.6-ew5-nel-8-44"; CAP, LO, HI = 180.0, -500.0, 4000.0

# ---- mirror CSV
c = pd.read_csv(CSV, usecols=["delivery_utc", "realised_available", "market.day_ahead_price_eur_mwh", "market.realised_price_eur_mwh",
                              "forecasts.wind.forecasters_mw", "forecasts.load.forecasters_mw"])
c["t"] = pd.to_datetime(c.delivery_utc, utc=True); c = c.drop_duplicates("t", keep="last").set_index("t").sort_index()
arr = lambda s: np.array([json.loads(x) if isinstance(x, str) else [np.nan] * 4 for x in s], float)
c["wm"] = arr(c["forecasts.wind.forecasters_mw"]).mean(1); c["l2"] = arr(c["forecasts.load.forecasters_mw"])[:, 1]
c["da"] = c["market.day_ahead_price_eur_mwh"]
c["rt"] = np.where(c.realised_available.astype(str).str.lower() == "true", c["market.realised_price_eur_mwh"], np.nan)
last_settled = c.index[np.isfinite(c.rt)].max()
print("csv", c.index.min(), c.index.max(), "settled to", last_settled)

def day_z(day):
    t0 = pd.Timestamp(day, tz="UTC"); a, b = c.index.get_indexer([t0]), c.index.get_indexer([t0 - pd.Timedelta(hours=1)])
    if a[0] < 0 or b[0] < 0:
        return 0.0, 0.0
    jz = (c.wm.iloc[a[0]] - c.wm.iloc[b[0]] - 300.0) / 2300.0
    jl = np.clip((c.l2.iloc[a[0]] - c.l2.iloc[b[0]]) / 1200.0, -4, 4)
    return (float(jz) if np.isfinite(jz) else 0.0), (float(jl) if np.isfinite(jl) else 0.0)

# ---- logged live raws -> r_hat_ew (live EW bias re-implemented as in audit_2a9c2b4/h2h.py)
raw = {}
for l in open(ROOT / "runs/live/rhat_mm_raw.jsonl"):
    r = json.loads(l); t = pd.Timestamp(r["delivery_utc"]).tz_convert("UTC")
    if pd.Timestamp(r["gate"]).tz_convert("UTC") == t.floor("D") - pd.Timedelta(hours=12):
        raw[t] = (r.get("v2_raw"), r.get("arch_raw"))
F = pd.DataFrame([(t, a, b) for t, (a, b) in raw.items()], columns=["t", "v2", "ar"]).astype({"v2": float, "ar": float})
F = F.set_index("t").sort_index().join(c[["rt", "da"]], how="left").reset_index()
F["day"] = F.t.dt.strftime("%Y-%m-%d"); F["hour"] = F.t.dt.hour

def ew_bias(df, pred, days=21, prior=2.0, hl=5.0):
    t = df.t.dt.tz_convert(None).to_numpy(); tgt, pr, hr = df.rt.to_numpy(float), df[pred].to_numpy(float), df.hour.to_numpy()
    out = np.full(len(df), np.nan)
    for d, idx in df.groupby("day").indices.items():
        gate = (pd.Timestamp(d) - pd.Timedelta(hours=12)).to_datetime64()
        m = (t + np.timedelta64(1, "h") <= gate) & (t >= gate - np.timedelta64(days, "D")) & np.isfinite(tgt) & np.isfinite(pr)
        if m.sum() < 72:
            continue
        res = tgt[m] - pr[m]; w = 0.5 ** (np.maximum((gate - t[m]) / np.timedelta64(1, "D"), 0) / hl); gm = (w * res).sum() / w.sum()
        if abs(gm) > 100:
            continue
        for i in idx:
            mh = hr[m] == hr[i]
            out[i] = np.clip(((w[mh] * res[mh]).sum() + prior * gm) / (w[mh].sum() + prior) if mh.sum() >= 3 else gm, -100, 100)
    return out

bv, ba = ew_bias(F, "v2"), ew_bias(F, "ar")
F["r_ew"] = np.where(np.isfinite(bv) & np.isfinite(ba), 0.5 * (F.v2 + bv) + 0.5 * (F.ar + ba), np.where(np.isfinite(bv), F.v2 + bv, F.ar + ba))
Z = {d: day_z(d) for d in F.day.unique()}
F["jz"] = F.day.map(lambda d: Z[d][0]); F["jlz"] = F.day.map(lambda d: Z[d][1])
h = F.hour.to_numpy()
F["x_wn"] = np.where(h < 6, F.jz, 0.0); F["x_wd"] = np.where((h >= 6) & (h < 18), F.jz * np.where(h < 12, 1.0, 0.5), 0.0)
F["x_we"] = np.where(h >= 18, F.jz, 0.0); F["x_l"] = F.jlz * np.where(h < 12, 1.0, 0.5)
F["ex_w"] = 25.0 * F.x_wn + 12.0 * F.x_we; F["ex_l"] = -6.0 * F.x_l
# shape14: mean demeaned hourly spread profile of days D-15..D-2 (>=20 h each, >=7 days), as in audit_2a9c2b4 prep.py
sp = (c.rt - c.da).rename("y").to_frame(); sp["day"] = sp.index.strftime("%Y-%m-%d"); sp["h"] = sp.index.hour
P = sp.pivot_table(index="day", columns="h", values="y", aggfunc="first"); P.index = pd.to_datetime(P.index)
Rr = P.sub(P.mean(1), axis=0)[P.notna().sum(1) >= 20]; SH = {}
for d in F.day.unique():
    d0 = pd.Timestamp(d); w_ = Rr[(Rr.index >= d0 - pd.Timedelta(days=15)) & (Rr.index < d0 - pd.Timedelta(days=1))]
    SH[d] = w_.mean() if len(w_) >= 7 else None
F["sh"] = [float(SH[d][hh]) if SH[d] is not None and np.isfinite(SH[d][hh]) else 0.0 for d, hh in zip(F.day, F.hour)]

# ---- final non-voided books
books = {}
for l in open(ROOT / "runs/live/pnl.jsonl"):
    try:
        r = json.loads(l)
    except Exception:
        continue
    if not r.get("voided_by"):
        books[r["day"]] = r
F["c_live"] = np.nan; F["q_own"] = 0.0; F["q_book"] = 0.0; F["mode"] = ""
OB = {}
for d, r in books.items():
    if not r["strategy"].endswith(LIVE):
        continue
    hb = {}
    for x in r["hours"]:
        hb.setdefault(int(x["hour"]), []).append((x["side"], float(x["price"]), float(x["mw"]), float(x.get("filled") or 0)))
    uni = len(r["hours"]) >= 470 and max(sum(1 for o in v if o[0] == "buy") for v in hb.values()) == 10
    for hh, v in hb.items():
        OB[(d, hh)] = [(s, p, m) for s, p, m, _ in v]
        i = F.index[(F.day == d) & (F.hour == hh)]
        if not len(i):
            continue
        bs, ss = [p for s, p, *_ in v if s == "buy"], [p for s, p, *_ in v if s == "sell"]
        F.loc[i, "q_own"] = sum((1 if s == "buy" else -1) * f for s, _, _, f in v)
        F.loc[i, "q_book"] = sum((1 if s == "buy" else -1) * m for s, _, m, _ in v)
        F.loc[i, "mode"] = "uni" if uni else "fb"
        if uni and bs and ss:
            F.loc[i, "c_live"] = 0.5 * (max(bs) + min(ss))
F["aq"] = F.c_live - F.r_ew - F.ex_w - F.ex_l
dayh = F.hour >= 6
F["s_part"] = np.where(dayh, F.aq - 0.6 * (2.0 * F.sh + 80.0 * F.x_wd), F.aq - 24.0 * F.jz)  # S-hat + holiday + clipping residual

W = F[(F["mode"] != "") & np.isfinite(F.rt) & np.isfinite(F.r_ew)].copy()
print("U60 hours", len(W), "days", W.day.nunique(), W.day.min(), W.day.max(), "fallback days", W[W["mode"] == "fb"].day.nunique())
n = W[(W["mode"] == "uni") & (W.hour < 6)]
b = np.linalg.lstsq(np.c_[np.ones(len(n)), 24.0 * n.jz], n.aq, rcond=None)[0]
print(f"VALIDATION night aq = a + b*24jz: a={b[0]:+.2f} b={b[1]:.3f} (expect 0, 1)  resid sd={np.std(n.aq - b[0] - b[1] * 24 * n.jz):.2f} EUR  "
      f"|resid|<1 EUR share={np.mean(np.abs(n.aq - 24 * n.jz) < 1):.2f}")

u = W[(W["mode"] == "uni") & (W.hour >= 6)]
b = np.linalg.lstsq(np.c_[np.ones(len(u)), u.sh, u.x_wd], u.aq, rcond=None)[0]
print(f"VALIDATION day aq = a + b1*sh + b2*jz*jw: a={b[0]:+.2f} b1={b[1]:.2f} (live 1.2) b2={b[2]:.1f} (live 48)")
for nm in ("s_part", "sh", "x_wd"):
    print(f"   corr({nm}, rt - r_ew) on U60 day hours = {np.corrcoef(u[nm], u.rt - u.r_ew)[0, 1]:+.3f}   sd(0.6-scaled part) = "
          f"{np.std(u.s_part if nm == 's_part' else 0.6 * (2 * u.sh if nm == 'sh' else 80 * u.x_wd)):.1f} EUR")

# ---- walk-forward fits (train on t+1h <= gate, refit daily, no intercept)
X1 = ["x_wn", "x_wd", "x_we", "x_l"]; X5 = ["aq", "ex_w", "ex_l"]
tt = F.t.dt.tz_convert(None).to_numpy(); y = (F.rt - F.r_ew).to_numpy(float)
coef1, coef5 = {}, {}
for d in sorted(W.day.unique()):
    gate = (pd.Timestamp(d) - pd.Timedelta(hours=12)).to_datetime64(); m = (tt + np.timedelta64(1, "h") <= gate) & np.isfinite(y)
    coef1[d] = np.linalg.lstsq(F.loc[m, X1].to_numpy(float), y[m], rcond=None)[0]
    m5 = m & (F["mode"] == "uni").to_numpy() & np.isfinite(F.aq.to_numpy(float))
    coef5[d] = np.linalg.lstsq(F.loc[m5, X5].to_numpy(float), y[m5], rcond=None)[0] if F.loc[m5, "day"].nunique() >= 10 else np.ones(3)
for d in (min(coef1), sorted(coef1)[len(coef1) // 2], max(coef1)):
    print(f"P1 slopes {d} wn/wd/we/l = {np.round(coef1[d], 1)}  P5 aq/ex_w/ex_l = {np.round(coef5[d], 2)}")

def centres(r):
    d, hh = r.day, r.hour
    k1 = coef1[d] @ r[X1].to_numpy(float)
    C = {"P0": r.r_ew, "P3": r.r_ew + r.ex_w + r.ex_l, "P1": r.r_ew + k1,
         "P11": r.r_ew + 24.0 * r.x_wn + 48.0 * r.x_wd + r.ex_w + r.ex_l}  # explicit pruned formula (= P10 without residuals)
    if r["mode"] == "uni":
        C["BASE"] = r.c_live
        C["P5"] = r.r_ew + coef5[d] @ r[X5].to_numpy(float)
        C["P4"] = r.r_ew + 0.5 * (r.c_live - r.r_ew)
        C["P7"] = r.c_live - (0.5 * 0.6 * 80.0 * r.x_wd)
        C["P8"] = r.c_live - (r.s_part if hh >= 6 else 0.0)                    # drop S-hat chain, keep leverage
        C["P9"] = r.c_live - 1.2 * r.sh * (hh >= 6)                            # drop shape14
        C["P10"] = r.c_live - ((r.s_part + 1.2 * r.sh) if hh >= 6 else 0.0)    # drop both: r_ew + jumps only
    else:
        C["FIX"] = r.r_ew + 0.6 * float(np.clip(r.q_book, -CAP, CAP)) + r.ex_w + r.ex_l
    return {k: rmm.convex_mm_ladder(float(v), CAP, CAP, 10, LO, HI) for k, v in C.items()}

def ladder_q(o, p):
    return sum(v if (s == "buy" and lim > p) else -v if (s == "sell" and lim < p) else 0.0 for s, lim, v in o)

def proxy(o, da, kap, q_own):
    lo, hi = da - 400.0, da + 400.0
    for _ in range(50):
        mid = 0.5 * (lo + hi)
        lo, hi = (mid, hi) if mid - da - kap * (ladder_q(o, mid) - q_own) < 0 else (lo, mid)
    return ladder_q(o, hi), hi

# ---- curve re-clear where curves exist, proxy everywhere
cf = rc.curves(); rows = []; kap_rows = []
for d in sorted(W.day.unique()):
    f = cf.get(d); prods = json.loads(Path(f).read_text()).get("products") if f else None
    if prods:
        for pr in prods:
            t = pd.Timestamp(pr["delivery_start"]).tz_convert("UTC"); i = W.index[W.t == t]
            if not len(i):
                continue
            r = W.loc[i[0]]; pp = np.asarray(pr["price_eur_mwh"], float)
            Sb, Db = rc.strip(pp, np.asarray(pr["cumulative_supply_mw"], float), np.asarray(pr["cumulative_demand_mw"], float), OB.get((d, r.hour), []))
            kap = (rc.reclear(pp, Sb, Db, [("buy", HI, 50.0)])[1] - rc.reclear(pp, Sb, Db, [("sell", LO, 50.0)])[1]) / 100.0
            kap_rows.append((r.hour, kap))
            rr = dict(day=d, h=r.hour, rt=r.rt, da=r.da, q_own=r.q_own, mode=r["mode"], src="curve")
            V = centres(r); V["OWN"] = OB.get((d, r.hour), [])
            for k, o in V.items():
                rr[k + "|q"], rr[k + "|cp"] = rc.reclear(pp, Sb, Db, o)
            rows.append(rr)
K = pd.DataFrame(kap_rows, columns=["h", "k"]).groupby("h").k.median().clip(lower=0.01)
print("kappa EUR/MW by hour (median of curves):", np.round(K.values, 3).tolist())
for _, r in W.iterrows():
    rr = dict(day=r.day, h=r.hour, rt=r.rt, da=r.da, q_own=r.q_own, mode=r["mode"], src="proxy")
    V = centres(r); V["OWN"] = OB.get((r.day, r.hour), [])
    for k, o in V.items():
        rr[k + "|q"], rr[k + "|cp"] = proxy(o, r.da, float(K.get(r.hour, 0.05)), r.q_own)
    rows.append(rr)
R = pd.DataFrame(rows); R.to_parquet("/tmp/model_prune/rows.parquet")
cur_days = set(R[R.src == "curve"].day)

def pnl(x, n_, k):
    return (x[n_ + "|q"] * (x.rt - k * (x[n_ + "|q"] - x.q_own) - x[n_ + "|cp"])).groupby(x.day).sum()

def st(dl):
    dl = dl.dropna(); s = dl.std(ddof=1)
    return f"{dl.mean():+8.0f}/d t={dl.mean() / s * np.sqrt(len(dl)) if s > 0 else 0:+5.2f} ex5={dl.sort_values().iloc[:-5].mean():+7.0f} worst={dl.min():+8.0f} n={len(dl)}"

def dd(s):
    c_ = s.cumsum(); return (c_ - c_.cummax()).min()

ow = R[(R.src == "curve")]
print("\nVALIDATION OWN re-clear vs logged: |q_own - q| median", round(float((ow["OWN|q"] - ow.q_own).abs().median()), 2),
      "MW, |cp-da| median", round(float((ow["OWN|cp"] - ow.da).abs().median()), 2), "EUR")
U = R[R["mode"] == "uni"]
for k in (0.0087, 0.02, 0.028):
    print(f"\n==== k={k}")
    sets = {"curve(re-clear)": U[U.src == "curve"], "proxy(no-curve days)": U[(U.src == "proxy") & ~U.day.isin(cur_days)],
            "proxy(all days)": U[U.src == "proxy"]}
    for nm, x in sets.items():
        base = pnl(x, "BASE", k)
        print(f"-- {nm}: BASE {base.mean():+.0f}/d  t={base.mean() / base.std() * np.sqrt(len(base)):+.2f}  worst {base.min():+.0f}  maxDD {dd(base):+.0f}  days {len(base)}")
        for v in ("OWN", "P1", "P0", "P3", "P5", "P4", "P7", "P8", "P9", "P10", "P11"):
            p_ = pnl(x, v, k)
            print(f"   {v:5s} level {p_.mean():+8.0f}/d worst {p_.min():+8.0f} maxDD {dd(p_):+9.0f} | d vs BASE {st(p_ - base)}")
    if k == 0.02:
        a = pnl(U[U.src == "curve"], "P1", k) - pnl(U[U.src == "curve"], "BASE", k)
        bb = (pnl(U[U.src == "proxy"], "P1", k) - pnl(U[U.src == "proxy"], "BASE", k)).reindex(a.index)
        print(f"   proxy validity on curve days: corr(day d P1-BASE curve vs proxy) = {np.corrcoef(a, bb)[0, 1]:.2f}")
        xp = U[U.src == "proxy"]; dlt = pnl(xp, "P1", k) - pnl(xp, "BASE", k); md = sorted(dlt.index)[len(dlt) // 2]
        print(f"   P1-BASE halves (proxy all): 1st {st(dlt[dlt.index < md])} | 2nd {st(dlt[dlt.index >= md])}")
        for v in ("P10", "P11", "P9"):
            dv = pnl(xp, v, k) - pnl(xp, "BASE", k)
            print(f"   {v}-BASE halves: 1st {st(dv[dv.index < md])} | 2nd {st(dv[dv.index >= md])}")
        for blk, hs in (("night 0-5", range(0, 6)), ("day 6-17", range(6, 18)), ("eve 18-23", range(18, 24))):
            xb = xp[xp.h.isin(hs)]; print(f"   P1-BASE {blk}: {st(pnl(xb, 'P1', k) - pnl(xb, 'BASE', k))}")
FB = R[(R["mode"] == "fb")]
if len(FB):
    print("\n==== fallback days (OWN = fallback book actually sent), k=0.02")
    for src in ("curve", "proxy"):
        x = FB[FB.src == src]
        if len(x):
            o = pnl(x, "OWN", 0.02)
            for v in ("FIX", "P1"):
                print(f"   {src}: {v} - OWN {st(pnl(x, v, 0.02) - o)}  (OWN level {o.mean():+.0f}/d)")
