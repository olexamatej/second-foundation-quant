"""sf_r9_ms: meta-sizing 0.5x on likely-wrong-direction days (pre-registered in PREREG.md).

  .venv/bin/python -I research/sf_r9_ms/run.py live    # re-clear base / half book (HB14) -> data/sf_r9_ms/live.parquet
  .venv/bin/python -I research/sf_r9_ms/run.py hist    # fixed-price proxy base / half    -> data/sf_r9_ms/hist.parquet
  .venv/bin/python -I research/sf_r9_ms/run.py feats   # nlr (dayside_direction build) + Lhat -> data/sf_r9_ms/feats.parquet
  .venv/bin/python -I research/sf_r9_ms/run.py score   # rules M1/M2, paired stats -> out_score.txt
Read-only, no API. The scale is a day-level choice, so each day stores the full book and the 0.5x book; arms pick per day.
"""
from __future__ import annotations

import glob, json, sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "research/sf_mayjun"))
import cf  # noqa: E402
from cf import sh, ld, rs, rd  # noqa: E402

OUT = ROOT / "data/sf_r9_ms"
T = np.arange(6, 24)
KS = cf.KS
K0 = 0.0195
SCALE = 0.5
LIVE = ("2025-03-01", "2026-08-17")
BOOKS = ("nohb", "base", "half")  # nohb = global bias only (harness check vs dayside_commit), base = HB14, half = HB14 x0.5


def live() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    F26 = pd.read_parquet(ROOT / "data/sf_shadow/feats.parquet")
    F25 = cf.feats25()
    F = pd.concat([F25[F25.index < F26.index.min()], F26]).sort_index()
    F = F[~F.index.duplicated(keep="last")]
    sp_s = sh.realised_spreads()
    P = sh.Panel(F, sp_s)
    sp = sh.all_spreads()
    _, mk, _ = ld.round_data()
    L26 = json.loads((ROOT / "data/sf_shadow/limits.json").read_text())
    lo26, kn = cf.live_orders26(), cf.krejzac_net()
    rows = []
    for day in P.days:
        ds = str(day.date())
        if not (LIVE[0] <= ds <= LIVE[1]):
            continue
        cv = cf.curves(ds)
        hrs = [day + pd.Timedelta(hours=h) for h in range(24)]
        if cv is None or not sp_s.reindex(hrs).notna().all():
            continue
        f = P.F[P.F.index.floor("D") == day]
        if len(f) != 24:
            continue
        gate = sh.gate_of(day)
        sh.masked(sp, day)
        assert P.spdf[P.spdf.delivery_utc < gate].delivery_utc.max() < gate
        S = P.S(day).to_numpy()
        if not np.isfinite(S).all():
            continue
        dhat = P.F.d_hat[P.F.index < day].to_dict()
        kda = sh.known_da(day)
        bias, nb = rd.bias(kda, gate, dhat)
        if nb < rd.MIN_HOURS or not np.isfinite(bias) or abs(bias) > rd.MAX_ABS_BIAS:
            bias = 0.0
        hb = rd.hour_bias(kda, gate, dhat, pd.Timedelta(days=14), rd.HOUR_MIN) if bias != 0.0 else {}
        lim = {**cf.DEF26, **{k: v for k, v in L26.get(ds, {}).items() if k in cf.DEF26}} if ds >= "2026" else cf.DEF26
        n, lo, hi = int(lim["max_orders_per_side_per_product"]), float(lim["price_floor_eur_mwh"]), float(lim["price_cap_eur_mwh"])
        bk = {b: {} for b in BOOKS}
        for h in T:
            s = S[h]
            if not (np.isfinite(s) and s != 0):
                continue
            d0 = float(f.d_hat.iloc[h])
            bk["nohb"][h] = rs.ladder(s, d0 + bias, 60.0, n, lo, hi)
            ob = rs.ladder(s, d0 + hb.get(h, bias), 60.0, n, lo, hi)
            bk["base"][h] = ob
            bk["half"][h] = [(sd, p, v * SCALE) for sd, p, v in ob]
        if ds >= "2026":
            def live_fn(h, ds=ds):
                lv = lo26.get((ds, h), [])
                return [(sd, p, mw) for sd, p, mw, _ in lv], sum(f_ if sd == "buy" else -f_ for sd, _, _, f_ in lv)
        else:
            def live_fn(h, ds=ds):
                q = kn.get((ds, h), 0.0)
                return ([("buy", np.inf, q)] if q > 0 else [("sell", -np.inf, -q)] if q < 0 else []), q
        res = cf.reclear(bk, cv, mk, day, live_fn)
        row = {"day": ds, "m": float(np.mean(S[T])), "nhb": len(hb)}
        for b in BOOKS:
            for K in KS:
                row[f"{b}@{K}"] = float(res[b][K].sum())
        rows.append(row)
        print(ds, round(row["m"], 1), len(hb), {b: round(row[f"{b}@{K0}"]) for b in BOOKS}, flush=True)
    pd.DataFrame(rows).to_parquet(OUT / "live.parquet")


def hist() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    H = pd.read_parquet(ROOT / "research/overlay/hist_shat.parquet").set_index("delivery_utc")
    H = H[(H.index >= "2023-07-01") & (H.index < "2025-01-01")].dropna(subset=["s_hat", "spread"])
    rows = []
    for day, g in H.groupby(H.index.floor("D")):
        if len(g) != 24:
            continue
        S, spr = g.s_hat.to_numpy(), g.spread.to_numpy()
        q = np.clip(S / (2 * sh.K_REAL), -60, 60)
        q[:6] = 0.0
        row = {"day": str(day.date()), "m": float(S[T].mean())}
        for b, sc in (("base", 1.0), ("half", SCALE)):
            for K in KS:
                row[f"{b}@{K}"] = float((sc * q * (spr - K * sc * q)).sum())
        rows.append(row)
    pd.DataFrame(rows).to_parquet(OUT / "hist.parquet")


def feats() -> None:
    """Day features: nlr (history from dayside_direction days.parquet, live recomputed with its live_rows), Lhat, cap era."""
    sys.path.insert(0, str(ROOT / "research/dayside_direction"))
    import build  # noqa: E402
    D = pd.read_parquet(ROOT / "data/dayside_direction/days.parquet")
    nl_h = D[D.period == "hist"].nlr
    Fl, _ = build.live_rows()
    nl_l = Fl.nlr
    chk = pd.concat([D[D.period == "live"].nlr, nl_l], axis=1, join="inner").dropna()
    print("live nlr recompute vs days.parquet: n", len(chk), "max|Δ|", float((chk.iloc[:, 0] - chk.iloc[:, 1]).abs().max()))
    pl = pd.read_parquet(ROOT / "data/dayside_leaders/pred_live.parquet").Lhat
    ph = pd.read_parquet(ROOT / "data/dayside_leaders/pred_hist.parquet").Lhat
    cap = {}
    for f in glob.glob(str(ROOT / "data/krejzac/days/*.json")):
        x = json.loads(Path(f).read_text())
        cap[x["day"]] = x.get("cap_mw")
    X = pd.DataFrame({"nlr": pd.concat([nl_h, nl_l]), "Lhat": pd.concat([ph, pl])})
    X = X[~X.index.duplicated(keep="last")]
    X.index = X.index.strftime("%Y-%m-%d")
    X["cap"] = X.index.map(cap)
    X.to_parquet(OUT / "feats.parquet")
    print(X.describe().to_string())


# ---------------- scoring ----------------
def rules(D: pd.DataFrame) -> pd.DataFrame:
    """Per-day scale for M1/M2; inputs are day-D gate values only, tercile from strictly prior days."""
    D = D.sort_values("day").reset_index(drop=True)
    a = D.m.abs()
    terc = a.shift(1).rolling(90, min_periods=30).quantile(1 / 3)
    sm, sn, sl = np.sign(D.m), np.sign(D.nlr), np.sign(D.Lhat)
    m1 = D.nlr.notna() & (sn != 0) & (sm != sn)
    m2 = terc.notna() & D.Lhat.notna() & (a < terc) & (sm != sl)
    return D.assign(terc=terc, M1=np.where(m1, SCALE, 1.0), M2=np.where(m2, SCALE, 1.0))


def tstat(y):
    y = pd.Series(y).dropna()
    return y.mean() / y.std(ddof=1) * np.sqrt(len(y)) if len(y) > 2 and y.std() > 0 else np.nan


def st(x: pd.Series, days: pd.Series) -> dict:
    x = x.reset_index(drop=True); days = days.reset_index(drop=True)
    mo = x.groupby(days.str[:7]).sum()
    mid = days.iloc[len(days) // 2]
    h1, h2 = x[days < mid], x[days >= mid]
    return {"n": len(x), "mean": x.mean(), "t": tstat(x), "ex5": x.drop(x.nlargest(5).index).mean(),
            "mo+": int((mo > 0).sum()), "mo-": int((mo < 0).sum()), "h1": h1.mean(), "t_h1": tstat(h1),
            "h2": h2.mean(), "t_h2": tstat(h2), "mid": mid}


def fmt(d):
    return (f"n {d['n']:3d} Δ {d['mean']:+7.0f} €/d t {d['t']:+5.2f} ex5 {d['ex5']:+7.0f} mo +{d['mo+']}/-{d['mo-']} "
            f"halves {d['h1']:+.0f} (t {d['t_h1']:+.2f}) / {d['h2']:+.0f} (t {d['t_h2']:+.2f}) split {d['mid']}")


def arm_pnl(D, arm, K):
    return np.where(D[arm] < 1, D[f"half@{K}"], D[f"base@{K}"])


def score() -> None:
    X = pd.read_parquet(OUT / "feats.parquet")
    lines = []
    P = lambda s="": (lines.append(s), print(s))
    res = {}
    for per, p, Ks in (("hist", OUT / "hist.parquet", KS), ("live", OUT / "live.parquet", KS)):
        D = pd.read_parquet(p).merge(X, left_on="day", right_index=True, how="left")
        D = rules(D)
        P(f"\n== {per} {D.day.min()}..{D.day.max()} n {len(D)}  base {D[f'base@{K0}'].mean():+.0f} €/d  half {D[f'half@{K0}'].mean():+.0f} €/d"
          f"  nlr avail {D.nlr.notna().mean():.2f}  Lhat avail {D.Lhat.notna().mean():.2f}")
        if per == "live":
            P(f"   harness check: nohb (global bias) {D[f'nohb@{K0}'].mean():+.0f} €/d; HB14 − nohb {(D[f'base@{K0}'] - D[f'nohb@{K0}']).mean():+.0f} €/d "
              f"(t {tstat(D[f'base@{K0}'] - D[f'nohb@{K0}']):+.2f}); days with per-hour bias {(D.nhb > 0).mean():.2f}")
            C = pd.read_parquet(ROOT / "data/dayside_commit/live.parquet")[["day", f"base@{K0}"]].merge(D[["day", f"nohb@{K0}"]], on="day")
            P(f"   vs dayside_commit base: n {len(C)} max|Δ| {np.abs(C.iloc[:, 1] - C.iloc[:, 2]).max():.2f} €/d")
        for arm in ("M1", "M2"):
            on = D[arm] < 1
            w = D[f"base@{K0}"]
            P(f"  {arm}: scaled days {int(on.sum())} ({on.mean():.2f}); base on scaled days {w[on].mean():+.0f} €/d, on others {w[~on].mean():+.0f} €/d")
            for K in Ks:
                x = pd.Series(arm_pnl(D, arm, K)) - D[f"base@{K}"]
                s = st(x, D.day)
                P(f"    K{K:<6} " + fmt(s))
                if K == K0:
                    res[(per, arm)] = s
                    P("      months: " + " ".join(f"{k[2:]}:{v / 1e3:+.0f}" for k, v in x.groupby(D.day.str[:7]).sum().items()))
                    if per == "live":
                        for cap in (20, 60):
                            sel = (D.cap == cap).to_numpy()
                            s2 = st(x[sel], D.day[sel])
                            res[(f"live{cap}", arm)] = s2
                            P(f"      era {cap} MW: " + fmt(s2))
                        sel = D.Lhat.notna().to_numpy()
                        P(f"      days with Lhat: " + fmt(st(x[sel], D.day[sel])))
    P("\n== tiers (K 0.0195)")
    for arm in ("M1", "M2"):
        h, l = res[("hist", arm)], res[("live", arm)]
        z = (h["t"] + l["t"]) / np.sqrt(2)
        A = h["t"] >= 2 and l["mean"] >= 0 and l["ex5"] > 0
        B = z >= 2 and h["mean"] > 0 and l["mean"] > 0
        Lt = l["t_h1"] >= 2 and l["t_h2"] >= 2 and l["ex5"] > 0
        v = "PASS" if (A or B) else "SHADOW" if Lt else "KILL"
        P(f"  {arm}: hist Δ {h['mean']:+.0f} t {h['t']:+.2f} | live Δ {l['mean']:+.0f} t {l['t']:+.2f} ex5 {l['ex5']:+.0f} | z {z:+.2f} | "
          f"A {A} B {B} L {Lt} -> {v}")
    (HERE / "out_score.txt").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    {"live": live, "hist": hist, "feats": feats, "score": score}[sys.argv[1]]()
