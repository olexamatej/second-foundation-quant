# vendored verbatim from a3689ec:research/_archive/sf_mayjun/cf.py (deleted in 6d5dfea)
"""Task 2: counterfactual live books, re-cleared on the released DA curves (the research/sf_shadow method). Read-only,
no API. Every input is cached already (feeds /tmp/sfrefit2, rd /tmp/sfrefit, curves in data/{sf_shadow,orders_decode}/curves
and research/live_impact/cache).

Base = the live book v2rs-kguard-nosolar-thermal-nuc-h13-nonight, rebuilt by sf_shadow.Panel (Ŝ' = Ŝ_v2r + drift + thermal,
limits off D̂ + v2rd bias, bot/strategy_v2rs.ladder). Pre-declared variants (7, counted):
  solar   Ŝ' + solar_geometry adjustment (SF_V2RB_SOLAR=1)
  night   also trade 00–05 UTC (NIGHT_OFF_UTC = frozenset())
  h13off  WEAK_S = 0 (the aggressive half always +20)
  wind    Ŝ' + wind_level adjustment (WIND_LEVEL = True)
  k1c30   drift shift K 0.5 → 1.0, cap 15 → 30 (faster, larger level tracking; decomposition: gap is on one-way days)
  s25cfg  solar + night together (the spring-2025 configuration)
  f20     full book at +20 when |Ŝ'| ≥ 20 (sf_shadow F20; size on strong days)

Re-clear per hour: our live orders are removed from the released curve, the variant's tranches are added, DA and fills
come from shadow_eval.clear_book, realised = settlement + K·net_live − K·net_variant, K = 0.0195 (bot K_REAL; 0.0087 and
0.028 also stored). 2026: live orders exactly from runs/live/pnl.jsonl. 2025 (no local order log after 04-15): our
filled net per hour from data/krejzac is removed as a price-insensitive order (it filled, so it was inframarginal).

  .venv/bin/python research/sf_mayjun/cf.py            # -> data/sf_mayjun/cf_days.parquet (+ feats25.parquet cache)
"""
from __future__ import annotations

import glob, json, sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT, ROOT / "kit", ROOT / "research/sf60_refit2", ROOT / "research/sf_conf_size", ROOT / "research/shadow_eval",
          ROOT / "research/sf_shadow"):
    sys.path.insert(0, str(p))
import run as sh  # noqa: E402  research/sf_shadow/run.py
import livedata as ld  # noqa: E402
from bot import strategy_v2r as v2r, strategy_v2rs as rs, strategy_v2rd as rd, wind_level  # noqa: E402
from evaluate import clear_book, remove  # noqa: E402

OUT = ROOT / "data/sf_mayjun"
VARIANTS = ("live", "solar", "night", "h13off", "wind", "k1c30", "s25cfg", "f20")
KS = (0.0087, 0.0195, 0.028)
WIN26 = ("2026-03-05", "2026-06-21")
WIN25 = ("2025-03-05", "2025-07-30")  # 20 MW era; evaluated at 20 MW / 1 order (as live then) and at 60 MW / 10
DEF26 = {"max_buy_mw_per_product": 60.0, "max_sell_mw_per_product": 60.0, "max_orders_per_side_per_product": 10,
         "price_floor_eur_mwh": -500.0, "price_cap_eur_mwh": 1200.0}
CURVE_DIRS = [ROOT / "data/sf_shadow/curves", ROOT / "data/sf_mayjun/curves", ROOT / "data/orders_decode/curves", ROOT / "research/live_impact/cache"]


def curves(ds: str):
    for d in CURVE_DIRS:
        p = d / f"curves_{ds}.json"
        if p.exists():
            j = json.loads(p.read_text())
            if j.get("products"):
                return {pd.Timestamp(q["delivery_start"]).tz_convert("UTC"): tuple(
                    np.asarray(q[k], float) for k in ("price_eur_mwh", "cumulative_supply_mw", "cumulative_demand_mw"))
                    for q in j["products"]}
    return None


def feats25() -> pd.DataFrame:
    p = OUT / "feats25.parquet"
    if p.exists():
        return pd.read_parquet(p)
    from features import feats
    sp, res = sh.all_spreads(), []
    for day in pd.date_range("2025-01-10", "2025-08-31", freq="D", tz="UTC"):
        b = ld.brief(day)
        if len(b["outlook"]) < 24 or "_forecasts" not in b:
            continue
        f = feats(b, sh.masked(sp, day), True)
        if f is None:
            continue
        o = pd.DataFrame(b["outlook"]).set_index(pd.DatetimeIndex(pd.to_datetime([r["delivery_utc"] for r in b["outlook"]], utc=True)))
        for tech in ("load", "wind", "solar"):
            f[tech] = o[[f"{tech}_forecaster_{i}" for i in range(1, 5)]].astype(float).mean(axis=1).reindex(f.index).to_numpy()
        f["netload"] = f.load - f.wind - f.solar
        res.append(f)
    F = pd.concat(res).sort_index()
    F.to_parquet(p)
    return F


def live_orders26() -> dict:
    out = {}
    for ds, r in sh.live_rows().items():
        for h in r["hours"]:
            out.setdefault((ds, int(h["hour"])), []).append((h["side"], float(h["price"]), float(h["mw"]), float(h["filled"])))
    return out


def krejzac_net() -> dict:
    out = {}
    for f in glob.glob(str(ROOT / "data/krejzac/days/2025-*.json")):
        d = json.loads(Path(f).read_text())
        for h in d["hours"]:
            out[(d["day"], int(h["hour_utc"]))] = float(h.get("our_net_mwh") or 0.0)
    return out


def books(P: sh.Panel, day: pd.Timestamp, lim: dict, sp: pd.DataFrame) -> tuple[dict, dict]:
    """Per variant {hour: [tranches]} plus per-hour inputs."""
    f = P.F[P.F.index.floor("D") == day]
    assert len(f) == 24
    gate = sh.gate_of(day)
    b_ = ld.brief(day)
    m = sh.masked(sp, day)
    pr = v2r.predict(b_, m, physical_solar=True)
    sol = pr.set_index(pd.DatetimeIndex(pd.to_datetime(pr.delivery_utc, utc=True))).solar_adjustment.reindex(f.index).to_numpy()
    try:
        wnd = np.broadcast_to(np.asarray(wind_level.spread_adjustment(b_, m), float), (24,)).copy()
    except Exception:
        wnd = np.zeros(24)
    d05 = P.drift(day)
    spd = P.spdf[P.spdf.delivery_utc < gate]
    on = P.store[P.store.index < day - pd.Timedelta(days=1)]
    d10 = P.cb.shift(spd, on, day, 1.0, 10.0, 5, 30.0) or 0.0
    S = P.S(day).to_numpy()
    dhat = P.F.d_hat[P.F.index < day].to_dict()
    da = sh.known_da(day)
    bias, nb = rd.bias(da, gate, dhat)
    if nb < rd.MIN_HOURS or not np.isfinite(bias) or abs(bias) > rd.MAX_ABS_BIAS:
        bias = 0.0
    n = int(lim["max_orders_per_side_per_product"])
    lo, hi = float(lim["price_floor_eur_mwh"]), float(lim["price_cap_eur_mwh"])
    out = {v: {} for v in VARIANTS}
    for i, (t, r) in enumerate(f.iterrows()):
        h, ref = t.hour, float(r.d_hat + bias)
        night = h in sh.NIGHT_OFF_UTC
        sv = {"live": S[i], "solar": S[i] + sol[i], "night": S[i], "h13off": S[i], "wind": S[i] + wnd[i],
              "k1c30": S[i] - d05 + d10, "s25cfg": S[i] + sol[i], "f20": S[i]}
        for v, s in sv.items():
            if night and v not in ("night", "s25cfg"):
                continue
            if not np.isfinite(s) or s == 0:
                continue
            cap = float(lim[f"max_{'buy' if s > 0 else 'sell'}_mw_per_product"])
            if v == "h13off":
                ws = rs.WEAK_S; rs.WEAK_S = 0.0
                try:
                    ob = rs.ladder(s, ref, cap, n, lo, hi)
                finally:
                    rs.WEAK_S = ws
            elif v == "f20" and abs(s) >= 20.0 and n >= 2:
                ob = rs._tranches(s, ref, min(cap, abs(s) / (2 * sh.K_REAL)), n, lo, hi, rs.OFF)
            else:
                ob = rs.ladder(s, ref, cap, n, lo, hi)
            out[v][h] = ob
    inp = {"S": S, "solar": sol, "wind": wnd, "d05": d05, "d10": d10, "on_pred_diff": float(np.nanmax(np.abs(
        pr.s_hat.to_numpy() - f.on.to_numpy())))}
    return out, inp


def reclear(bk: dict, cv: dict, mk: dict, day: pd.Timestamp, live_fn) -> dict:
    """{variant: {K: (pnl, per-hour pnl array)}}."""
    res = {v: {K: np.zeros(24) for K in KS} for v in bk}
    for h in range(24):
        t = day + pd.Timedelta(hours=h)
        if t not in cv or t not in mk:
            continue
        rm, net_live = live_fn(h)
        c0 = remove(cv[t], rm)
        settle = float(mk[t]["settlement_price_eur_mwh"])
        for v, b in bk.items():
            ob = b.get(h, [])
            if not ob:
                continue
            da, fills = clear_book(c0, ob)
            net = sum(f if sd == "buy" else -f for (sd, _, _), f in zip(ob, fills))
            for K in KS:
                res[v][K][h] = net * (settle + K * net_live - K * net - da)
    return res


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    F26 = pd.read_parquet(ROOT / "data/sf_shadow/feats.parquet")
    F25 = feats25()
    F = pd.concat([F25[F25.index < F26.index.min()], F26]).sort_index()
    F = F[~F.index.duplicated(keep="last")]
    sp_s = sh.realised_spreads()
    P = sh.Panel(F, sp_s)
    sp = sh.all_spreads()
    _, mk, _ = ld.round_data()
    L26 = json.loads((ROOT / "data/sf_shadow/limits.json").read_text())
    lo26, kn = live_orders26(), krejzac_net()
    rows = []
    days = [d for d in P.days if WIN25[0] <= str(d.date()) <= WIN25[1] or WIN26[0] <= str(d.date()) <= WIN26[1]]
    for day in days:
        ds = str(day.date())
        cv = curves(ds)
        if cv is None or not sp_s.reindex([day + pd.Timedelta(hours=h) for h in range(24)]).notna().all():
            continue
        if ds >= "2026":
            lims = {"60": {**DEF26, **{k: v for k, v in L26.get(ds, {}).items() if k in DEF26}}}

            def live_fn(h, ds=ds):
                lv = lo26.get((ds, h), [])
                return [(sd, p, mw) for sd, p, mw, _ in lv], sum(f if sd == "buy" else -f for sd, _, _, f in lv)
        else:
            lims = {"20": {**DEF26, "max_buy_mw_per_product": 20.0, "max_sell_mw_per_product": 20.0,
                           "max_orders_per_side_per_product": 1}, "60": DEF26}

            def live_fn(h, ds=ds):
                q = kn.get((ds, h), 0.0)
                return ([("buy", np.inf, q)] if q > 0 else [("sell", -np.inf, -q)] if q < 0 else []), q
        for cap, lim in lims.items():
            bk, inp = books(P, day, lim, sp)
            res = reclear(bk, cv, mk, day, live_fn)
            row = {"day": ds, "cap": cap, "d05": inp["d05"], "d10": inp["d10"], "pred_diff": inp["on_pred_diff"],
                   "actual": (sh.live_rows().get(ds) or {}).get("pnl_eur") if ds >= "2026" else None}
            for v in VARIANTS:
                for K in KS:
                    row[f"{v}@{K}"] = float(res[v][K].sum())
                row[f"{v}@h"] = res[v][0.0195].tolist()
            row["S"] = inp["S"].tolist(); row["solar"] = inp["solar"].tolist(); row["wind"] = inp["wind"].tolist()
            if ds >= "2026":  # parity of the rebuilt live book with the bot's actual tranches
                ok = tot = 0
                for h, ob in bk["live"].items():
                    lv = sorted((sd, round(p, 2), round(mw, 3)) for sd, p, mw, _ in lo26.get((ds, h), []))
                    tot += 1; ok += lv == sorted((sd, round(p, 2), round(mw, 3)) for sd, p, mw in ob)
                row["parity"] = ok / max(tot, 1)
            rows.append(row)
        print(ds, {k: round(v) for k, v in rows[-1].items() if k.endswith("@0.0195")}, flush=True)
    pd.DataFrame(rows).to_parquet(OUT / "cf_days.parquet")


if __name__ == "__main__":
    main()
