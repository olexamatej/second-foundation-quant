"""Stage 2: re-clear live H13 vs Ŝ + γ·o on the live base curves (sf_r5_nh/out/hours_base.pkl, read-only),
plus the 550-d history fixed-price sign proxy and the crowd-net correlation.
γ: walk-forward OLS coefficient on o in spread ~ 1 + Ŝ + o, hours 06-23 of days <= D-2, clipped [0, 3], >= 60 days.
Run: .venv/bin/python -I research/sf_r6_pv/evalc.py
"""
import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from bot import strategy_v2rs as rs  # noqa: E402
from bot._v2_backtest import clear_book  # noqa: E402

HERE = Path(__file__).resolve().parent
NH = ROOT / "research/sf_r5_nh/out"
OUT = HERE / "out"
LO, HI = -500.0, 4000.0
KS = (0.0087, 0.02, 0.028)


def gamma_wf(s, o, y, day, start_days=60):
    """Per day D: OLS coef on o in y ~ 1 + s + o over hours of days <= D-2 (expanding). Returns Series day->γ."""
    df = pd.DataFrame({"s": s, "o": o, "y": y, "day": day}).dropna()
    df = df[df.index.hour >= 6]
    days = sorted(df.day.unique())
    # cumulative normal-equation sums per day
    X = np.column_stack([np.ones(len(df)), df.s, df.o])
    XtX = {d: np.zeros((3, 3)) for d in days}
    Xty = {d: np.zeros(3) for d in days}
    for d, g in df.groupby("day"):
        A = np.column_stack([np.ones(len(g)), g.s, g.o])
        XtX[d] = A.T @ A
        Xty[d] = A.T @ g.y.to_numpy()
    out, cA, cb, n = {}, np.zeros((3, 3)), np.zeros(3), 0
    alld = pd.date_range(days[0], days[-1] + pd.Timedelta(days=2), freq="D")
    for D in alld:
        prev = D - pd.Timedelta(days=2)
        if prev in XtX:
            cA += XtX[prev]; cb += Xty[prev]; n += 1
        out[D] = float(np.clip(np.linalg.solve(cA, cb)[2], 0, 3)) if n >= start_days else np.nan
    return pd.Series(out)


def stats(d):
    d = d.dropna()
    t = d.mean() / d.std(ddof=1) * np.sqrt(len(d)) if d.std() > 0 else np.nan
    ex5 = d.drop(d.nlargest(5).index)
    mo = d.groupby(d.index.strftime("%Y-%m")).sum()
    return dict(n=len(d), mean=d.mean(), t=t, ex5=ex5.sum(), ex5_mean=ex5.mean(), tot=d.sum(),
                mpos=int((mo > 0).sum()), mneg=int((mo < 0).sum()), months=mo)


def fmt(st):
    return (f"{st['mean']:+6.0f}/d t {st['t']:+5.2f} ex5 {st['ex5']/1e3:+6.0f}k ({st['ex5_mean']:+.0f}/d) "
            f"tot {st['tot']/1e3:+6.0f}k mo +{st['mpos']}/−{st['mneg']} (n {st['n']})")


# ---------------- live ----------------
ol = pd.read_parquet(OUT / "overlay_live.parquet")
sh = pd.read_parquet(NH / "shat_full.parquet").set_index("delivery_utc")
lv = sh[["s_final", "spread"]].join(ol[["o", "dev_wind", "dev_solar", "dev_load"]], how="inner")
lv["day"] = lv.index.floor("D")
g_live = gamma_wf(lv.s_final, lv.o, lv.spread, lv.day)
print("live γ walk-forward: first", g_live.dropna().index.min().date(), "| quantiles over 07-31..",
      g_live["2025-07-31":].describe()[["min", "25%", "50%", "75%", "max"]].round(3).to_dict())

recs = pickle.load(open(NH / "hours_base.pkl", "rb"))
T = pd.DatetimeIndex([r["t"] for r in recs])
O = ol.o.reindex(T).to_numpy()
G = g_live.reindex(T.floor("D")).to_numpy()
S = np.array([r["s"] for r in recs])
ok = np.isfinite(O) & np.isfinite(G)
print(f"re-clear hours {len(recs)}, with overlay {ok.sum()}, days {len(set(T.floor('D')))}")


def run(s_vec):
    out = np.zeros((len(recs), len(KS))); na = np.zeros(len(recs))
    for j, (r, s) in enumerate(zip(recs, s_vec)):
        rs.WEAK_S = 13.0 if r["day"] >= "2026-01-26" else 0.0  # as logged (H13 live from 01-26)
        if not np.isfinite(s) or s == 0:
            continue
        bk = rs.ladder(float(s), r["d"], 60.0, 10, LO, HI)
        if not bk:
            continue
        _, pb, fb = clear_book(r["p"], r["S"], r["D"], bk)
        n = float(sum(f if o[0] == "buy" else -f for o, f in zip(bk, fb)))
        na[j] = n
        for i, k in enumerate(KS):
            out[j, i] = n * (r["real"] - k * (n - r["net_act"]) - pb)
    return pd.DataFrame(out, index=T, columns=[f"K{k}" for k in KS]), na


def h13_all(s_vec):
    """Variant run with H13 forced on (WEAK_S 13) for all days: the current live book."""
    old = run.__globals__["rs"].WEAK_S
    return old


base, nb = run(S)
arms = {"wf γ": np.where(ok, S + np.nan_to_num(G) * np.nan_to_num(O), S),
        "γ≡1 physical": np.where(np.isfinite(O), S + np.nan_to_num(O), S)}
days = sorted(set(T.floor("D")))
mid = days[len(days) // 2]
lines, daily = [], {}
for nm, v in arms.items():
    dh, na = run(v)
    dd = (dh - base).groupby(T.floor("D")).sum()
    daily[nm] = dd
    flips = (np.sign(v) != np.sign(S)).mean()
    print(f"\n=== {nm}: flips {flips:.3f} of hours, flip→long {((v > 0) & (S < 0)).mean():.3f} ===")
    for w, m in [("full 07-31..04-25", slice(None)), (f"H1 ..{(mid - pd.Timedelta(days=1)).date()}", dd.index < mid),
                 (f"H2 {mid.date()}..", dd.index >= mid)]:
        for k in KS:
            st = stats(dd.loc[m, f"K{k}"])
            print(f"  {w:24s} K{k}: {fmt(st)}")
    st = stats(dd["K0.02"])
    print("  months (K0.02, k€):", (st["months"] / 1e3).round(0).to_dict())
    print("  top-5 days:", (dd["K0.02"].nlargest(5) / 1e3).round(1).to_dict())
    print("  worst-5 days:", (dd["K0.02"].nsmallest(5) / 1e3).round(1).to_dict())
    print("  H13-only (>= 2026-01-26):", fmt(stats(dd.loc[dd.index >= "2026-01-26", "K0.02"])))
    # hourly sign hit (spread known) on flipped hours
    real_sp = lv.spread.reindex(T).to_numpy()
    fl = (np.sign(v) != np.sign(S)) & np.isfinite(real_sp)
    if fl.any():
        print(f"  flipped hours n {fl.sum()}: new side right {(np.sign(v[fl]) == np.sign(real_sp[fl])).mean():.3f}")

print("\nbaseline H13 re-cleared:", {c: f"{base[c].groupby(T.floor('D')).sum().mean():+.0f}/d" for c in base})

# ---------------- crowd ----------------
cr = pd.read_parquet(NH / "hours.parquet")
cr.index = pd.to_datetime(cr.day).dt.tz_localize("UTC") + pd.to_timedelta(cr.hour, "h")
j = pd.DataFrame({"o": ol.o, "net": cr.net, "crowd": cr.crowd, "s": sh.s_final, "sp": sh.spread}).dropna()
j = j[(j.index >= "2025-07-31") & (j.index.hour >= 6)]
print(f"\ncrowd (07-31.., 06-23 UTC, n {len(j)}): corr(o, net) {j.o.corr(j.net):+.3f}, corr(o, crowd ex-us) {j.o.corr(j.crowd):+.3f}, "
      f"corr(Ŝ, net) {j.s.corr(j.net):+.3f}, corr(o, Ŝ) {j.o.corr(j.s):+.3f}")
r_res = j.sp - np.polyval(np.polyfit(j.s, j.sp, 1), j.s)
print(f"   corr(o, spread) {j.o.corr(j.sp):+.3f}, corr(o, spread−b·Ŝ) {j.o.corr(r_res):+.3f}")
for tech in ["wind", "solar", "load"]:
    x = ol[f"dev_{tech}"].reindex(j.index)
    print(f"   dev_{tech}: corr(net) {x.corr(j.net):+.3f}, corr(spread) {x.corr(j.sp):+.3f}, corr(resid) {x.corr(r_res):+.3f}")

# ---------------- history sign proxy (fixed price, 60 MW sign book, hours 06-23) ----------------
hs = pd.read_parquet(ROOT / "research/overlay/hist_shat.parquet").set_index("delivery_utc")
oh = pd.read_parquet(OUT / "overlay_hist.parquet")
hh = hs[["s_hat", "spread"]].join(oh[["o"]], how="inner")
hh["day"] = hh.index.floor("D")
g_h = gamma_wf(hh.s_hat, hh.o, hh.spread, hh.day)
hh["g"] = g_h.reindex(hh.day).to_numpy()
hh = hh[(hh.index >= "2023-07-01") & (hh.index.hour >= 6)].dropna()
for nm, sn in [("wf γ", hh.s_hat + hh.g * hh.o), ("γ≡1", hh.s_hat + hh.o)]:
    dp = 60 * hh.spread * (np.sign(sn) - np.sign(hh.s_hat))
    st = stats(dp.groupby(hh.day).sum())
    print(f"history proxy {nm}: {fmt(st)}; γ median {hh.g.median():.3f}; flips {(np.sign(sn) != np.sign(hh.s_hat)).mean():.3f}")
# same proxy on live for comparability
lp = lv[(lv.index >= "2025-07-31") & (lv.index.hour >= 6)].copy()
lp["g"] = g_live.reindex(lp.day).to_numpy()
lp = lp.dropna()
dp = 60 * lp.spread * (np.sign(lp.s_final + lp.g * lp.o) - np.sign(lp.s_final))
print("live proxy wf γ (same fixed-price metric, 07-31..):", fmt(stats(dp.groupby(lp.day).sum())))
pd.DataFrame({k: v["K0.02"] for k, v in daily.items()}).to_csv(OUT / "daily_delta_K002.csv")
