"""Live counterfactual (shadow) evaluation of ladder candidates against the live v2rs book. See README.md.

Read-only, no API. Inputs: $SF_SNAP (default /tmp/sfx/shadow: pnl.jsonl, v2rd_dhat.jsonl, bot.jsonl,
fuel_anchor.json copied from the VM), live curves in data/orders_decode/curves and research/scripts/live_impact/cache.

  .venv/bin/python research/shadow_eval/evaluate.py
"""
from __future__ import annotations

import json, os, sys
from contextlib import contextmanager
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from bot import strategy_v2 as v2, strategy_v2rd as v2rd, strategy_v2rs as v2rs  # noqa: E402
from bot.impact import clear, _insert_level  # noqa: E402

SNAP = Path(os.environ.get("SF_SNAP", "/tmp/sfx/shadow"))
OUT = Path(__file__).resolve().parent / "out"
CURVE_DIRS = (ROOT / "data/orders_decode/curves", ROOT / "research/scripts/live_impact/cache")
LO, HI = -500.0, 4000.0
K_LIVE = 0.0195  # v2.K_REAL of the live book (inversion of |Ŝ| from q)
K_REALISED = (0.0087, 0.0195, 0.028)  # realised-side self-impact, EUR/MWh per MW
CANDS = {"A": dict(k_real=0.0195, off=20.0), "B": dict(k_real=0.0195, off=0.0),
         "C": dict(k_real=0.010, off=20.0), "D": dict(k_real=0.028, off=20.0)}
SETTINGS = ("actual", "p60", "p180")
PROJ = {"p60": (60.0, 10), "p180": (180.0, 10)}


# ---------- inputs ----------
def live_days() -> dict:
    best = {}
    for line in (SNAP / "pnl.jsonl").read_text().splitlines():
        r = json.loads(line)
        if r.get("voided_by") is None and (r["day"] not in best or r["revision"] >= best[r["day"]]["revision"]):
            best[r["day"]] = r
    return best


def known_da(days: dict) -> pd.DataFrame:
    """DA per delivery hour from the live pnl log (+ the older live_impact cache), with the day it settled."""
    rows = {}
    for f in sorted((ROOT / "research/scripts/live_impact/cache").glob("data_*.json")):
        for m in json.loads(f.read_text()).get("market", []):
            if m.get("day_ahead_price_eur_mwh") is not None:
                rows[pd.Timestamp(m["delivery_start"]).tz_convert("UTC")] = m["day_ahead_price_eur_mwh"]
    for d, r in days.items():
        for h in r["hours"]:
            if h.get("da") is not None:
                rows[pd.Timestamp(f"{d} {h['hour']}:00", tz="UTC")] = h["da"]
    s = pd.DataFrame({"delivery_utc": list(rows), "da": list(rows.values())}).sort_values("delivery_utc")
    return s.reset_index(drop=True)


def dhat_store() -> dict:
    out = {}
    for line in (SNAP / "v2rd_dhat.jsonl").read_text().splitlines():
        try:
            r = json.loads(line)
            out[pd.Timestamp(r["delivery_utc"]).tz_convert("UTC")] = float(r["d_hat"])
        except Exception:
            continue
    return out


def fuel_info():
    modes = {}
    for line in (SNAP / "bot.jsonl").read_text().splitlines():
        r = json.loads(line)
        if r.get("dry_run") or "fuel_anchor" not in r:
            continue
        fa = r["fuel_anchor"]
        modes[r["day"]] = set(fa.get("sides", [])) if fa.get("mode") == "active" else set()
    # fuel_anchor.json keeps only 28 days; run.sh archives every pull, merge them all (a later copy wins per day)
    rec, merged = {}, {}
    files = sorted((SNAP / "fuel_archive").glob("fuel_anchor*.json"), key=lambda f: f.stat().st_mtime)
    for f in files + [SNAP / "fuel_anchor.json"]:
        if f.exists():
            merged.update(json.loads(f.read_text())["days"])
    for d, lst in merged.items():
        for hour, side, _vol, old, new in lst:
            rec.setdefault((d, int(hour), side), []).append(new - old)
    return modes, {k: float(np.mean(v)) for k, v in rec.items()}, {k[0] for k in rec}


def curve(day: str) -> dict | None:
    for d in CURVE_DIRS:
        f = d / f"curves_{day}.json"
        if f.exists():
            j = json.loads(f.read_text())
            if not j.get("products"):
                return None
            return {pd.Timestamp(p["delivery_start"]).tz_convert("UTC"): tuple(
                np.asarray(p[k], float) for k in ("price_eur_mwh", "cumulative_supply_mw", "cumulative_demand_mw"))
                for p in j["products"]}
    return None


def limits_for(r: dict) -> tuple[float, int]:
    """Round limits from the schedule: before 23:00 UTC 20 MW/1, 23:00–03:00 60 MW/10, after 180 MW/10."""
    t = pd.Timestamp(r["submitted_utc"]).tz_convert("UTC")
    n = max(pd.Series([h["hour"] for h in r["hours"]]).value_counts().max(), 1)
    if n == 1 or (t.hour >= 19 and t.hour < 23):
        return 20.0, 1
    return (60.0, 10) if t.hour >= 23 or t.hour < 3 else (180.0, 10)


# ---------- book and clearing ----------
@contextmanager
def params(k_real: float, off: float):
    k0, o0 = v2.K_REAL, v2rs.OFF
    v2.K_REAL, v2rs.OFF = k_real, off
    try:
        yield
    finally:
        v2.K_REAL, v2rs.OFF = k0, o0


def book(s_hat: float, ref: float, cap: float, n: int, k_real=K_LIVE, off=20.0):
    with params(k_real, off):
        return v2rs.ladder(s_hat, ref, cap, n, LO, HI)


def remove(c, tranches):
    p, s, d = c
    for side, lim, mw in tranches:
        if side == "buy":
            d = d - mw * (p <= lim)
        else:
            s = s - mw * (p >= lim)
    return p, s, d


def clear_book(c, tranches):
    """(DA, fills) after adding several same-hour limit orders; marginal tranches pro rata with the step."""
    p, s, d = (np.asarray(x, float) for x in c)
    tr = [t for t in tranches if t[2] > 0]
    if not tr:
        return clear(p, s, d)[0], []
    for _, lim, _ in tr:
        p, s, d = _insert_level(p, s, d, float(lim))
    ob = sum(np.where(p <= lim, mw, 0.0) for sd, lim, mw in tr if sd == "buy") if any(t[0] == "buy" for t in tr) else 0.0
    os_ = sum(np.where(p >= lim, mw, 0.0) for sd, lim, mw in tr if sd == "sell") if any(t[0] == "sell" for t in tr) else 0.0
    S, Dm = s + os_, d + ob
    da, q = clear(p, S, Dm)
    if not np.isfinite(da):
        return da, [0.0] * len(tranches)
    k = int(np.searchsorted(p, da))
    fb = fs = 1.0
    above = Dm[k + 1] if k + 1 < len(p) else 0.0
    if Dm[k] - above > 0:
        fb = float(np.clip((q - above) / (Dm[k] - above), 0.0, 1.0))
    below = S[k - 1] if k > 0 else 0.0
    if S[k] - below > 0:
        fs = float(np.clip((q - below) / (S[k] - below), 0.0, 1.0))
    fills = []
    for sd, lim, mw in tranches:
        if mw <= 0:
            fills.append(0.0)
        elif sd == "buy":
            fills.append(mw if lim > da else (mw * fb if lim == da else 0.0))
        else:
            fills.append(mw if lim < da else (mw * fs if lim == da else 0.0))
    return da, fills


# ---------- inversion of the live book ----------
def infer(live, ref_rebuilt, cap, n):
    """(Ŝ, ref used, capped?, ref implied or nan) from the live tranches of one hour."""
    sg = 1.0 if live[0][0] == "buy" else -1.0
    q = sum(t[2] for t in live)
    prices = np.sort([t[1] for t in live])
    capped = q > cap - 0.002 * len(live) - 1e-9
    if not capped:
        s = sg * 2 * K_LIVE * (q + 0.0005 * len(live))
        b0 = book(s, 0.0, cap, n)
        if len(b0) == len(live):
            ref_imp = float(np.mean(prices - np.sort([t[1] for t in b0])))
            return s, ref_imp, False, ref_imp
        return s, ref_rebuilt, False, float("nan")
    s0 = sg * 2 * K_LIVE * cap * 1.01
    b0 = book(s0, ref_rebuilt, cap, n)
    if len(b0) != len(live):
        return float("nan"), ref_rebuilt, True, float("nan")
    # capped: every limit moves 1:1 with |Ŝ| in the side's direction, so dŜ = d(limit)
    s = s0 + float(np.mean(prices - np.sort([t[1] for t in b0])))
    s = sg * max(abs(s), 2 * K_LIVE * cap)  # limit rounding can put |Ŝ| a hair under the cap boundary
    return s, ref_rebuilt, True, float("nan")


def tstat(x) -> float:
    x = np.asarray(x, float)
    return float(x.mean() / (x.std(ddof=1) / np.sqrt(len(x)))) if len(x) > 2 and x.std() > 0 else float("nan")


def main(lag_days: int = int(os.environ.get("SF_SHADOW_DA_LAG", "1"))):
    days = live_days()
    da_known = known_da(days)
    dh = dhat_store()
    modes, frec, frec_days = fuel_info()
    hrs, rep, skipped = [], [], []
    for day in sorted(days):
        r = days[day]
        if not r["strategy"].startswith("v2rs"):
            continue
        cv = curve(day) or {}
        if not cv:
            skipped.append((day, "no curve (book reproduction only)"))
        D = pd.Timestamp(day, tz="UTC")
        gate = D - pd.Timedelta(hours=12)
        known = da_known[da_known.delivery_utc < D - pd.Timedelta(days=lag_days - 1)]
        b, nb = v2rd.bias(known, gate, dh)
        if nb < v2rd.MIN_HOURS or not np.isfinite(b) or abs(b) > v2rd.MAX_ABS_BIAS:
            b = 0.0
        cap, n = limits_for(r)
        fuel_sides = modes.get(day, set())
        by_h = {}
        for h in r["hours"]:
            by_h.setdefault(int(h["hour"]), []).append(h)
        if fuel_sides and day not in frec_days:
            skipped.append((day, f"fuel active {sorted(fuel_sides)}, no record")); continue
        for hour, hs in sorted(by_h.items()):
            t = D + pd.Timedelta(hours=hour)
            if hs[0].get("realised") is None or t not in dh:
                continue
            live = [(h["side"], float(h["price"]), float(h["mw"])) for h in hs]
            if len({x[0] for x in live}) != 1:
                continue
            side = live[0][0]
            sg = 1.0 if side == "buy" else -1.0
            ref_store = dh[t] + b
            ref_reb = ref_store + (frec.get((day, hour, side), 0.0) if side in fuel_sides else 0.0)
            s, ref, capped, ref_imp = infer(live, ref_reb, cap, n)
            if not np.isfinite(s):
                continue
            a = book(s, ref, cap, n)
            lp, ap = np.sort([x[1] for x in live]), np.sort([x[1] for x in a])
            if t in cv:
                c0 = remove(cv[t], live)
                da_back, f_back = clear_book(c0, live)
            else:
                da_back, f_back = np.nan, [np.nan]
            own = sg * sum(float(h["filled"] or 0.0) for h in hs)
            rep.append({"day": day, "hour": hour, "cap": cap, "n": n, "capped": capped, "fuel": side in fuel_sides,
                        "ref_rebuilt": ref_reb, "ref_implied": ref_imp, "live_side": side, "a_side": a[0][0] if a else None,
                        "n_live": len(live), "n_a": len(a), "mw_live": sum(x[2] for x in live), "mw_a": sum(x[2] for x in a),
                        "lim_absdiff_max": float(np.max(np.abs(lp - ap))) if len(lp) == len(ap) else np.nan,
                        "da_logged": hs[0]["da"], "da_putback": da_back,
                        "fill_logged": sum(float(h["filled"] or 0) for h in hs), "fill_putback": sum(f_back)})
            if t not in cv:
                continue
            real0 = {k: hs[0]["realised"] + k * own for k in K_REALISED}
            rec = {"day": day, "hour": hour, "cap": cap, "n": n, "s_hat": s}
            for st in SETTINGS:
                cp, nn = (cap, n) if st == "actual" else PROJ[st]
                for cn, pr in CANDS.items():
                    tr = book(s, ref, cp, nn, **pr)
                    da, f = clear_book(c0, tr)
                    net = sum((1.0 if x[0] == "buy" else -1.0) * fi for x, fi in zip(tr, f))
                    rec[f"mw_{st}_{cn}"] = sum(f)
                    for k in K_REALISED:
                        rec[f"pnl_{st}_{cn}_{k}"] = net * (real0[k] - k * net - da) if np.isfinite(da) else 0.0
            hrs.append(rec)
    H, R = pd.DataFrame(hrs), pd.DataFrame(rep)
    OUT.mkdir(exist_ok=True)
    R.to_csv(OUT / "reproduction.csv", index=False)
    report(H, R, skipped, lag_days)


def report(H, R, skipped, lag_days):
    pd.set_option("display.width", 220)
    print(f"days evaluated {H.day.nunique()} ({H.day.min()}..{H.day.max()}), hours {len(H)}; DA lag {lag_days} d")
    for d, why in skipped:
        print(f"  skipped {d}: {why}")
    print("\n== reproduction of the live A book ==")
    print(f"re-clear with live tranches put back: max|DA−logged| {np.nanmax(np.abs(R.da_putback - R.da_logged)):.4f}  "
          f"max|fill−logged| {np.nanmax(np.abs(R.fill_putback - R.fill_logged)):.4f} MW (hours {len(R)})")
    u = R[~R.capped & R.ref_implied.notna()]
    print(f"uncapped hours: rebuilt D̂+bias vs ref implied by live limits: n {len(u)}  "
          f"max|Δ| {np.abs(u.ref_rebuilt - u.ref_implied).max():.3f}  median {np.abs(u.ref_rebuilt - u.ref_implied).median():.3f}  "
          f"share ≤0.03 € {(np.abs(u.ref_rebuilt - u.ref_implied) <= 0.03).mean():.3f}")
    for (cap, n), g in R.groupby(["cap", "n"]):
        print(f"A vs live, {int(cap)} MW/{n}: hours {len(g)}  side {(g.live_side == g.a_side).mean():.3f}  "
              f"tranches equal {(g.n_live == g.n_a).mean():.3f}  max|MW Δ| {np.abs(g.mw_live - g.mw_a).max():.3f}  "
              f"limit max|Δ| {g.lim_absdiff_max.max():.3f}  mean {g.lim_absdiff_max.mean():.3f}")
    H["month"] = H.day.str[:7]
    rows = []
    for st in SETTINGS:
        for (cap, n), Hs in (H.groupby(["cap", "n"]) if st == "actual" else [((PROJ[st][0], PROJ[st][1]), H)]):
            for k in K_REALISED:
                A = Hs.groupby("day")[f"pnl_{st}_A_{k}"].sum()
                for cn in CANDS:
                    if cn == "A":
                        continue
                    dd = Hs.groupby("day")[f"pnl_{st}_{cn}_{k}"].sum() - A
                    mo = (Hs.assign(dl=Hs[f"pnl_{st}_{cn}_{k}"] - Hs[f"pnl_{st}_A_{k}"]).groupby("month").dl.sum()
                          / Hs.groupby("month").day.nunique())
                    top = dd.sort_values().iloc[:-5] if len(dd) > 5 else dd.iloc[:0]
                    rows.append({"setting": st if st != "actual" else f"actual{int(cap)}x{n}", "K": k, "cand": cn,
                                 "days": len(dd), "A_eur_d": A.mean(), "delta_eur_d": dd.mean(), "t": tstat(dd),
                                 "drop_top5": top.mean() if len(top) else np.nan,
                                 "months_pos": int((mo > 0).sum()), "months_neg": int((mo < 0).sum())})
    S = pd.DataFrame(rows)
    S.to_csv(OUT / "summary.csv", index=False)
    H.to_csv(OUT / "daily_hours.csv", index=False)
    print("\n== paired daily Δ(X − A), €/day ==")
    print(S.round({"A_eur_d": 0, "delta_eur_d": 0, "t": 2, "drop_top5": 0}).to_string(index=False))
    print("\n== pre-registered rule ==")
    for cn in ("B", "C", "D"):
        p = S[(S.cand == cn) & S.setting.isin(["p60", "p180"])]
        ok1 = bool(((p.t >= 2.5) & (p.delta_eur_d > 0)).all())
        ok2 = bool((p.drop_top5 > 0).all())
        a = S[(S.cand == cn) & S.setting.str.startswith("actual") & ~S.setting.eq("actual20x1") & (S.days >= 10)]
        ok3 = bool((a.delta_eur_d >= 0).all())
        print(f"{cn}: t≥2.5 & Δ>0 all 6 cells {ok1}; drop-top-5 >0 {ok2}; actual≥10d not negative {ok3} "
              f"(cells: {len(a)}) -> {'SWITCH-candidate' if ok1 and ok2 and ok3 else 'keep A'}  min t {p.t.min():.2f}")


if __name__ == "__main__":
    main()
