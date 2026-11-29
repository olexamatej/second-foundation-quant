"""Live self-impact: K_DA (re-clearing live curves without our orders) and K_real (realised residual on net team flow).

One command (pre-registration and decision rule: README.md):
    .venv/bin/python research/live_impact/run.py [--no-fetch]

GET-only. Writes only under research/live_impact/{cache,out}/ and RESULTS.md. Never prints the API key.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
LI = ROOT / "research/scripts/live_impact"
sys.path[:0] = [str(LI), str(ROOT)]
import analyze  # noqa: E402
import teams  # noqa: E402
from bot.impact import PROFILE, PROFILE_VOLUMES, clear, impact_taker  # noqa: E402

CACHE, OUT = HERE / "cache", HERE / "out"
LAB = os.environ.get("SF_LAB_URL", "http://10.77.42.1/dashboard/")
KEY_FILE_DEFAULT = "/home/dev/.t3/userdata/secrets/files/c034e9e496b4b984686e4c27e55472f3"  # same as loop.sh
VOLS = (20.0, 60.0, 180.0)
K_DA_HIST_BOT, K_REAL_BOT = 0.0087, -0.0195


# ---------------------------------------------------------------- fetch (GET only)
def _lab(path: str) -> dict:
    with urllib.request.urlopen(LAB + path, timeout=20) as r:
        return json.loads(r.read())


def fetch_all() -> None:
    CACHE.mkdir(exist_ok=True)
    for f in list(LI.joinpath("cache").glob("curves_*.json")) + list(LI.joinpath("cache").glob("data_*.json")):
        if not (CACHE / f.name).exists():
            shutil.copy2(f, CACHE / f.name)  # seed from the older cache; incomplete data windows get refetched
    if not os.environ.get("SF_HACKATHON_API_KEY"):
        kf = Path(os.environ.get("SF_HACKATHON_API_KEY_FILE", KEY_FILE_DEFAULT))
        os.environ["SF_HACKATHON_API_KEY"] = kf.read_text().strip()
    import fetch

    fetch.CACHE = CACHE
    try:
        fetch.main()
    except Exception as e:  # keep going on the cache we have
        print("fetch error (continuing on cache):", type(e).__name__)
    for f in sorted(CACHE.glob("curves_*.json")):
        day = f.stem[7:]
        fn = CACHE / f"exec_{day}.json"
        if fn.exists():
            continue
        try:
            for r in _lab(f"api/agent/v1/rounds?day={day}").get("rounds", []):
                ex = _lab(f"api/agent/v1/rounds/{r['round_id']}/execution")
                st = ex.get("settlement") or {}
                if ex.get("status") == "reconciled" and not st.get("voided_by") and st.get("orders"):
                    fn.write_text(json.dumps(ex))
                    break
        except Exception as e:
            print("lab error", day, type(e).__name__)


# ---------------------------------------------------------------- pure helpers
def remove_orders(p: np.ndarray, S: np.ndarray, D: np.ndarray, orders) -> tuple[np.ndarray, np.ndarray]:
    """Curves without the given (side, limit, mw) orders. buy at L sits in D(q) for q <= L, sell in S(q) for q >= L."""
    S, D = S.copy(), D.copy()
    for side, lim, mw in orders:
        if side == "buy":
            D[p <= lim + 1e-9] -= mw
        elif side == "sell":
            S[p >= lim - 1e-9] -= mw
    return np.maximum(S, 0.0), np.maximum(D, 0.0)


def fill_at(o: pd.DataFrame, P: float) -> tuple[float, float]:
    b, s = o[o.side == "buy"], o[o.side == "sell"]
    fb = b.mw[b.price > P + 1e-9].sum() + 0.5 * b.mw[np.isclose(b.price, P)].sum()
    fs = s.mw[s.price < P - 1e-9].sum() + 0.5 * s.mw[np.isclose(s.price, P)].sum()
    return float(fb), float(fs)


def fe_ols(y: np.ndarray, X: np.ndarray, g: np.ndarray) -> tuple[np.ndarray, np.ndarray, int]:
    """Day fixed effects (within transform) with cluster-by-day SE."""
    d = pd.DataFrame(np.c_[y, X]).groupby(g).transform(lambda c: c - c.mean()).values
    yd, Xd = d[:, 0], d[:, 1:]
    b, *_ = np.linalg.lstsq(Xd, yd, rcond=None)
    e = yd - Xd @ b
    XtXi = np.linalg.pinv(Xd.T @ Xd)
    G = len(np.unique(g))
    meat = sum(np.outer(Xd[g == k].T @ e[g == k], Xd[g == k].T @ e[g == k]) for k in np.unique(g))
    V = XtXi @ meat @ XtXi * G / (G - 1)
    return b, np.sqrt(np.diag(V)), G


def origin_cluster(y: np.ndarray, x: np.ndarray, g: np.ndarray) -> tuple[float, float]:
    b = float(x @ y / (x @ x))
    e = y - b * x
    G = len(np.unique(g))
    meat = sum(float(x[g == k] @ e[g == k]) ** 2 for k in np.unique(g))
    return b, float(np.sqrt(meat * G / (G - 1)) / (x @ x))


def k_hist(v: float) -> float:
    i = PROFILE_VOLUMES.index(v)
    return float(np.mean([(PROFILE["buy"][h][i] + PROFILE["sell"][h][i]) / (2 * v) for h in range(24)]))


def verdict(k: float, se: float, R: float) -> str:
    lo, hi = k - 1.96 * se, k + 1.96 * se
    if not (lo <= K_REAL_BOT <= hi) and k > -0.005 and R < 1.5:
        return "A: recommend K_REAL = 0.010 for 180 MW"
    if k <= -0.015 or R > 1.5:
        return "B: keep K_REAL = 0.0195 and drop the +20 EUR aggression"
    if lo <= K_REAL_BOT <= hi and lo <= -0.005 <= hi:
        return "C: no change (insufficient power: CI contains both -0.0195 and -0.005)"
    return "C: no change"


# ---------------------------------------------------------------- frame
def build() -> pd.DataFrame:
    analyze.CACHE = CACHE
    beta, _ = analyze.fit_history()
    df = analyze.live_frame()
    load = analyze.view(df)["load"].to_dict()
    cb = analyze.cap_bias()
    rows = []
    for f in sorted(CACHE.glob("curves_*.json")):
        day = f.stem[7:]
        exf = CACHE / f"exec_{day}.json"
        prods = [p for p in json.loads(f.read_text())["products"] if p["delivery_start"] in load]
        if not prods or not exf.exists():
            continue
        ours = pd.DataFrame(json.loads(exf.read_text())["settlement"]["orders"])
        ours["t"] = pd.to_datetime(ours.delivery_utc, utc=True)
        nps = ours.groupby(["t", "side"]).agg(n=("submitted_mw", "size"), mw=("submitted_mw", "sum"))
        phase = 20 if (nps.n.max() <= 1 and nps.mw.max() <= 20.001) else 60
        nous = []
        for pr in prods:
            p = np.asarray(pr["price_eur_mwh"], float)
            S0 = np.asarray(pr["cumulative_supply_mw"], float)
            D0 = np.asarray(pr["cumulative_demand_mw"], float)
            o = ours[ours.t == pd.Timestamp(pr["delivery_start"])]
            S1, D1 = remove_orders(p, S0, D0, zip(o.side, o.limit_price_eur_mwh, o.submitted_mw))
            nous.append({**pr, "cumulative_supply_mw": S1.tolist(), "cumulative_demand_mw": D1.tolist()})
        others = teams.team_orders(nous, load, cb)
        for pr, pn in zip(prods, nous):
            t = pr["delivery_start"]
            p = np.asarray(pr["price_eur_mwh"], float)
            S1, D1 = np.asarray(pn["cumulative_supply_mw"]), np.asarray(pn["cumulative_demand_mw"])
            P = clear(p, np.asarray(pr["cumulative_supply_mw"], float), np.asarray(pr["cumulative_demand_mw"], float))[0]
            P1 = clear(p, S1, D1)[0]
            o = ours[ours.t == pd.Timestamp(t)]
            own = float((o.filled_mw * np.where(o.side == "buy", 1, -1)).sum())
            ot = others[others.delivery_start == t]
            fb, fs = fill_at(ot, P)
            cap = float(ot[ot.side == "buy_cap_est"].mw.sum())
            lim = [(r.side, r.price, r.mw) for r in ot.itertuples() if r.side in ("buy", "sell")]
            S2, D2 = remove_orders(p, S1, D1, lim)
            D2 = np.maximum(D2 - cap, 0.0)
            r = dict(t=t, day=day, phase=phase, P=P, P_noUs=P1, DA0=clear(p, S2, D2)[0], own=own,
                     oth_lim=fb - fs, cap=cap, n_ours=len(o))
            for v in VOLS:
                ib, isl = impact_taker(p, S1, D1, "buy", [v])[0], impact_taker(p, S1, D1, "sell", [v])[0]
                r[f"k{int(v)}"] = (ib - isl) / (2 * v)
            rows.append(r)
    h = pd.DataFrame(rows).set_index("t").join(df, how="inner")
    X = analyze.deltas(h, h)
    h["pred"] = np.c_[np.ones(len(X)), X.values] @ beta
    h["realised"] = h.settlement_price_eur_mwh
    h["da_err"] = h.P - h.day_ahead_price_eur_mwh
    h["flow"] = h.own + h.oth_lim + h.cap
    h["others"] = h.oth_lim + h.cap
    h["y_real"] = h.realised - h.DA0 - h.pred
    h["y_spread"] = h.realised - h.day_ahead_price_eur_mwh - h.pred
    h["dP_us"] = h.P - h.P_noUs
    return h


# ---------------------------------------------------------------- estimates
def estimate(h: pd.DataFrame) -> dict:
    g = h.day.values
    out: dict = {"hours": len(h), "days": int(h.day.nunique()),
                 "days_by_phase": {str(k): int(v) for k, v in h.groupby("phase").day.nunique().items()}}
    for v in VOLS:
        dm = h.groupby("day")[f"k{int(v)}"].mean()
        kh = k_hist(v)
        se = float(dm.std(ddof=1) / np.sqrt(len(dm))) if len(dm) > 1 else float("nan")
        out[f"K_DA_taker_{int(v)}"] = dict(k=float(dm.mean()), se=se, hist=kh, R=float(dm.mean() / kh), R_se=se / kh)
    m = h.own.abs() > 1e-6
    if m.sum() > 5:
        b, se = origin_cluster(h.dP_us[m].values, h.own[m].values, g[m.values])
        out["K_DA_own_orders"] = dict(k=b, se=se, n=int(m.sum()))
    for name, y in (("K_real", "y_real"), ("spread", "y_spread")):
        b, se, G = fe_ols(h[y].values, h[["flow"]].values, g)
        out[name] = dict(k=float(b[0]), se=float(se[0]), G=G)
        b, se, _ = fe_ols(h[y].values, h[["own", "others"]].values, g)
        out[name + "_split"] = dict(own=float(b[0]), own_se=float(se[0]), others=float(b[1]), others_se=float(se[1]))
    return out


def fmt(x: float, s: float) -> str:
    return f"{x:+.4f} ± {s:.4f}"


def report(h: pd.DataFrame) -> str:
    res = {"all": estimate(h)}
    for ph, hp in h.groupby("phase"):
        if hp.day.nunique() >= 3:
            res[f"phase{ph}"] = estimate(hp)
    a = res["all"]
    R, kr = a["K_DA_taker_180"], a["K_real"]
    v = verdict(kr["k"], kr["se"], R["R"])
    res["verdict"] = v
    OUT.mkdir(exist_ok=True)
    h.to_csv(OUT / "hours.csv")
    (OUT / "summary.json").write_text(json.dumps(res, indent=1))
    L = [f"# Live K results (generated by run.py; days {h.day.min()}..{h.day.max()})", "",
         f"**Verdict (pre-registered rule, README.md): {v}**", "",
         f"Clearing check: max |re-cleared DA − API DA| = {h.da_err.abs().max():.4f} EUR/MWh over {len(h)} hours.", "",
         "| sample | days | hours | K_DA taker 180 (hist) | R=live/hist | K_DA taker 60 | K_DA taker 20 | K_DA own orders | "
         "**K_real** (day FE) | spread resid on flow | K_real own / others |", "|" + "---|" * 11]
    for k, e in res.items():
        if not isinstance(e, dict):
            continue
        t = e["K_DA_taker_180"]
        oo = e.get("K_DA_own_orders")
        L.append(f"| {k} | {e['days']} | {e['hours']} | {fmt(t['k'], t['se'])} ({t['hist']:.4f}) | {t['R']:.2f} ± {t['R_se']:.2f} | "
                 f"{fmt(e['K_DA_taker_60']['k'], e['K_DA_taker_60']['se'])} | {fmt(e['K_DA_taker_20']['k'], e['K_DA_taker_20']['se'])} | "
                 f"{fmt(oo['k'], oo['se']) + f' (n={oo[chr(110)]})' if oo else '–'} | **{fmt(e['K_real']['k'], e['K_real']['se'])}** | "
                 f"{fmt(e['spread']['k'], e['spread']['se'])} | {fmt(e['K_real_split']['own'], e['K_real_split']['own_se'])} / "
                 f"{fmt(e['K_real_split']['others'], e['K_real_split']['others_se'])} |")
    lo, hi = kr["k"] - 1.96 * kr["se"], kr["k"] + 1.96 * kr["se"]
    L += ["", f"K_real 95 % CI [{lo:+.4f}, {hi:+.4f}] vs bot −0.0195; R = {R['R']:.2f} (bot K_DA_hist {K_DA_HIST_BOT}).",
          f"Flow sd (within day, MW/h): total {h.groupby('day').flow.transform(lambda c: c - c.mean()).std():.0f}, "
          f"own {h.groupby('day').own.transform(lambda c: c - c.mean()).std():.0f}.",
          "Theory: K_real −0.0195, spread slope −0.028. Signs: + net buy flow."]
    return "\n".join(L) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-fetch", action="store_true")
    a = ap.parse_args()
    if not a.no_fetch:
        fetch_all()
    md = report(build())
    (HERE / "RESULTS.md").write_text(md)
    print(md)


if __name__ == "__main__":
    main()
