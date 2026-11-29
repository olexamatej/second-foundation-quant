"""Offline forward-shadow logger: live book + C6 / F20 / E_nlrw_w90_c10, recomputed from GET caches. Never orders.

Idempotent; run as often as you like (systemd --user timer sf-shadow, every 10 min). Each run:
  1. extends the GET caches (/tmp/sfrefit rd chunks, /tmp/sfrefit2 gate feeds, data/sf_shadow/curves, limits),
     single-threaded and rate-limited so the live bot's own calls keep priority;
  2. rebuilds per-hour gate features for every new delivery day (research/sf_conf_size/features.feats, the bot's own
     frozen model) -> data/sf_shadow/feats.parquet;
  3. appends one decision row per delivery day >= START to data/sf_shadow/decisions.jsonl (gate-legal inputs only);
  4. once a day is settled and its DA curves are released, appends realised spread, proxy PnL, DA-curve re-clear PnL
     and the live bot's actual PnL (runs/live/pnl.jsonl, read-only) to data/sf_shadow/settled.jsonl.

  uv run python research/sf_shadow/run.py            # normal run
  uv run python research/sf_shadow/run.py --offline  # no API calls, use what is cached
"""
from __future__ import annotations

import argparse, fcntl, json, sys, time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT, ROOT / "kit", ROOT / "research/sf60_refit2", ROOT / "research/sf_conf_size", ROOT / "research/shadow_eval"):
    sys.path.insert(0, str(p))

OUT = ROOT / "data/sf_shadow"
RD, FD = Path("/tmp/sfrefit"), Path("/tmp/sfrefit2")
URL = "https://hackathon.ana.secfo.dev"
KEYFILE = Path.home() / ".config/sf-hackathon/api_key"
WARM_FROM = pd.Timestamp("2025-09-01", tz="UTC")  # feature warm-up (drift EWMA, C6 28 d, E 90 d windows)
RD_GRID0, RD_FROM, FD_FROM = date(2025, 1, 1), date(2025, 8, 20), date(2025, 9, 1)  # same grid as sf_r3/fetch.py
NIGHT_OFF_UTC = frozenset(range(6))  # bot/strategy.py NIGHT_OFF_UTC
K_REAL = 0.0195  # bot/strategy_v2.K_REAL
K_REALISED = (0.0087, 0.0195, 0.028)  # realised-side self-impact for the re-clear (AGENTS.md)
CANDS = ("live", "C6", "F20", "E")

# ---------- frozen candidate params (no re-tuning) ----------
C6_K, C6_BE, C6_M, C6_MIN_H = 28, 1.8, 0.5, 30  # sf_conf_size/eval.py "C6 adapt28"
F20_S = 20.0  # sf_conf_size/eval.py book(mode="agg20")
E_FEATS, E_W, E_LAM, E_CAP, E_MINN, E_HOURS = ("nl_ev", "ramp", "wind_ev"), 90, 50.0, 10.0, 45, range(16, 24)  # sf_search_level


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def log(*a) -> None:
    print(now(), *a, flush=True)


def jl_read(p: Path) -> list[dict]:
    return [json.loads(l) for l in p.read_text().splitlines() if l.strip()] if p.exists() else []


def jl_append(p: Path, row: dict) -> None:
    with p.open("a") as f:
        f.write(json.dumps(row, default=float) + "\n")


# ---------- GET-only API, polite to the live bot ----------
class Api:
    """GET calls only. ≥ SPACING s apart, only in seconds 12–26 of each 30 s round slot (the bot fetches its feeds
    right after a round opens), long backoff on 429. Gives up for this run after repeated 429s."""
    SPACING = 2.0

    def __init__(self):
        from sf_hackathon_client import GameClient
        self.c = GameClient(URL, KEYFILE.read_text().strip(), timeout=60.0, max_retries=0)
        self.last = 0.0
        self.calls = 0

    def __call__(self, fn):
        for k in range(4):
            while time.time() - self.last < self.SPACING or not 12 <= time.time() % 30 <= 26:
                time.sleep(0.25)
            self.last = time.time(); self.calls += 1
            try:
                return fn(self.c)
            except Exception as e:
                if "429" not in str(e):
                    raise
                log("429, backing off"); time.sleep(20 * (k + 1))
        raise RuntimeError("rate-limited; stopping this run")


def extend_caches(api: Api, cur: date, start: date | None) -> None:
    """Round data chunks up to the open round, gate feeds for closed rounds, curves + limits for logged days."""
    RD.mkdir(exist_ok=True); FD.mkdir(exist_ok=True)
    for i in range(1000):
        d = RD_GRID0 + timedelta(days=3 * i)
        if d > cur:
            break
        if d < RD_FROM:
            continue
        p = RD / f"rd_{d}.json"
        if p.exists():
            m = json.loads(p.read_text())["market"]
            if m and all(r.get("realised_available") for r in m) and len(m) >= 72:
                continue
        r = api(lambda c: c.get_round_data(delivery_from=d, delivery_to=d + timedelta(days=3)))
        p.write_text(json.dumps(r, default=str))
    d, opened = FD_FROM, round_opened()
    while d < cur:  # closed rounds only: the open round's feeds are still the bot's to fetch
        p = FD / f"feeds_{d}.json"
        if not p.exists() or stale_feeds(p, str(d), opened):
            r = api(lambda c: {"fc": c.get_forecasts(delivery_from=d, delivery_to=d + timedelta(days=1))["rows"],
                               "nt": c.get_outage_notices(delivery_from=d - timedelta(days=1), delivery_to=d + timedelta(days=1))["rows"]})
            p.write_text(json.dumps(r, default=str))
            drop_feats(str(d))
        d += timedelta(days=1)


def round_opened() -> dict[str, float]:
    """day -> epoch s by which that day's round had opened (bot submit time − 30 s; runs/live/bot.jsonl, read-only)."""
    out = {}
    for r in jl_read(ROOT / "runs/live/bot.jsonl"):
        if r.get("day") and r.get("utc") and not r.get("dry_run"):
            out.setdefault(r["day"], pd.Timestamp(r["utc"]).timestamp() - 30)
    return out


def stale_feeds(p: Path, day: str, opened: dict) -> bool:
    """A feeds file written before D's round opened misses gate-time forecast vintages (parity breaks)."""
    if day in opened and p.stat().st_mtime < opened[day]:
        return True
    return p.stat().st_size < 5000 and not json.loads(p.read_text())["fc"]  # empty forecasts = fetched too early


def drop_feats(day: str) -> None:
    p = OUT / "feats.parquet"
    if p.exists():
        F = pd.read_parquet(p)
        k = F.index.floor("D") != pd.Timestamp(day, tz="UTC")
        if not k.all():
            F[k].to_parquet(p)


def fetch_limits(api: Api | None, day: str) -> dict | None:
    """order_constraints of the round that delivered `day` (round id from runs/live/bot.jsonl, read-only)."""
    p = OUT / "limits.json"
    L = json.loads(p.read_text()) if p.exists() else {}
    if day in L:
        return L[day]
    if api is None:
        return None
    rid = None
    for r in jl_read(ROOT / "runs/live/bot.jsonl"):
        if r.get("day") == day and r.get("round") and not r.get("dry_run"):
            rid = r["round"]
    if rid is None:
        return None
    b = api(lambda c: c.get_round_brief(rid))
    L[day] = {**b["order_constraints"], "round": rid, "gate": str(b.get("simulated_gate_at"))}
    p.write_text(json.dumps(L, indent=0, default=str))
    return L[day]


def fetch_curves(api: Api | None, day: str) -> Path | None:
    p = OUT / "curves" / f"curves_{day}.json"
    if p.exists():
        return p
    if api is None:
        return None
    dd = date.fromisoformat(day)
    cv = api(lambda c: c.get_day_ahead_curves(delivery_from=dd, delivery_to=dd + timedelta(days=1)))
    if not (cv.get("days") or [{}])[0].get("available") or not cv.get("products"):
        return None
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(cv, default=str))
    return p


# ---------- features (bot's frozen model on rebuilt gate briefs) ----------
def gate_of(day: pd.Timestamp) -> pd.Timestamp:
    return day - pd.Timedelta(hours=12)  # strategy_v2._gate fallback; the API brief's simulated_gate_at agrees


def all_spreads() -> pd.DataFrame:
    import livedata as ld
    from bot import _v1_core as v1
    return pd.concat([v1.history_spreads()[["delivery_utc", "spread"]], ld.live_spreads()[["delivery_utc", "spread"]]],
                     ignore_index=True).drop_duplicates("delivery_utc", keep="last").sort_values("delivery_utc", ignore_index=True)


def masked(sp: pd.DataFrame, day: pd.Timestamp) -> pd.DataFrame:
    """Only spreads of products that started before D's gate (D−1 12:00). Asserted, not trusted."""
    m = sp[sp.delivery_utc < gate_of(day)]
    assert m.delivery_utc.max() < gate_of(day) <= day - pd.Timedelta(hours=12)
    return m


def update_feats(last: pd.Timestamp) -> pd.DataFrame:
    import livedata as ld
    from features import feats
    p = OUT / "feats.parquet"
    F = pd.read_parquet(p) if p.exists() else pd.DataFrame()
    have = set(F.index.floor("D")) if len(F) else set()
    sp, new = None, []
    for day in pd.date_range(WARM_FROM, last, freq="D"):
        if day in have:
            continue
        b = ld.brief(day)
        if len(b["outlook"]) < 24 or "_forecasts" not in b:
            continue
        if sp is None:
            sp = all_spreads()
        f = feats(b, masked(sp, day), True)
        if f is None:
            continue
        o = pd.DataFrame(b["outlook"]).set_index(pd.DatetimeIndex(pd.to_datetime([r["delivery_utc"] for r in b["outlook"]], utc=True)))
        for tech in ("load", "wind", "solar"):  # gate outlook consensus, as sf_search_level/build.py
            f[tech] = o[[f"{tech}_forecaster_{i}" for i in range(1, 5)]].astype(float).mean(axis=1).reindex(f.index).to_numpy()
        f["netload"] = f.load - f.wind - f.solar
        new.append(f)
    if new:
        F = pd.concat([F, *new]).sort_index()
        F = F[~F.index.duplicated(keep="first")]
        F.to_parquet(p)
        log("feats +", len(new), "days, last", F.index.max().date())
    return F


# ---------- the book ----------
def realised_spreads() -> pd.Series:
    import livedata as ld
    return ld.live_spreads().set_index("delivery_utc").spread


def known_da(day: pd.Timestamp) -> pd.DataFrame:
    """DA of products that ended by D's gate (strategy_v2rd.bias window), from the round data market rows."""
    import livedata as ld
    _, mk, _ = ld.round_data()
    rows = [(t, r["day_ahead_price_eur_mwh"]) for t, r in mk.items() if r.get("day_ahead_price_eur_mwh") is not None
            and t + pd.Timedelta(hours=1) <= gate_of(day)]
    return pd.DataFrame(rows, columns=["delivery_utc", "da"])


class Panel:
    """Per-hour Ŝ' = Ŝ_v2r + v2rb drift (own Ŝ history) + thermal, plus the gate-legal trailing inputs per day."""

    def __init__(self, F: pd.DataFrame, sp: pd.Series):
        from bot import _v2rb_core as cb
        self.F, self.sp, self.cb = F, sp, cb
        self.spdf = sp.rename("spread").rename_axis("delivery_utc").reset_index()
        self.days = sorted(F.index.floor("D").unique())
        self._drift: dict = {}
        # The bot's drift reads its own Ŝ_v2r store (runs/live/v2rb_shat.jsonl, read-only); the rebuild fills gaps.
        bot = {pd.Timestamp(r["delivery_utc"]).tz_convert("UTC"): float(r["s_hat"]) for r in jl_read(ROOT / "runs/live/v2rb_shat.jsonl")}
        self.store = F.on.copy()
        self.store.update(pd.Series(bot))
        self.store = pd.concat([self.store, pd.Series(bot)[~pd.Series(bot).index.isin(F.index)]]).sort_index()

    def drift(self, day) -> float:
        if day not in self._drift:
            spd = self.spdf[self.spdf.delivery_utc < gate_of(day)]
            on = self.store[self.store.index < day - pd.Timedelta(days=1)]  # days ≤ D−2 only (daily_residuals uses ≤ D−2 anyway)
            self._drift[day] = self.cb.shift(spd, on, day, 0.5, 10.0, 5, 15.0) or 0.0
        return self._drift[day]

    def S(self, day) -> pd.Series:
        f = self.F[self.F.index.floor("D") == day]
        return f.on + self.drift(day) + f.th

    def hist(self, day, k: int) -> pd.DataFrame:
        """Hourly rows of complete settled days in (D−2−k, D−2]: S, sstr, spread. Gate-legal (asserted)."""
        lo, hi = day - pd.Timedelta(days=2 + k), day - pd.Timedelta(days=2)
        ds = [d for d in self.days if lo < d <= hi]
        rows = []
        for d in ds:
            f = self.F[self.F.index.floor("D") == d]
            s = self.sp.reindex(f.index)
            if s.notna().sum() < 24:
                continue
            rows.append(pd.DataFrame({"S": self.S(d), "sstr": f.sstr, "spread": s, "netload": f.netload, "wind": f.wind}))
        H = pd.concat(rows) if rows else pd.DataFrame(columns=["S", "sstr", "spread", "netload", "wind"])
        assert not len(H) or H.index.max() < gate_of(day) - pd.Timedelta(hours=12)  # nothing after D−2 23:00
        return H

    def c6_edge(self, day) -> float:
        H = self.hist(day, C6_K)
        dis = H[np.sign(H.sstr) != np.sign(H.S)]
        e = np.sign(dis.S) * dis.spread
        return float(e.mean()) if len(e) >= C6_MIN_H else float("nan")

    def e_adj(self, day) -> float:
        """sf_search_level ridge_level(D, 'res_ev', [nl_ev, ramp, wind_ev], 90, λ 50, cap 10, no intercept)."""
        H = self.hist(day, E_W - 2)  # days [D−90, D−2]
        if not len(H):
            return 0.0

        def daily(X):
            ev = X[X.index.hour >= 16]
            g = ev.groupby(ev.index.floor("D"))
            D = pd.DataFrame({"nl_ev": g.netload.mean(), "wind_ev": g.wind.mean()})
            nl = X.netload.groupby([X.index.floor("D"), X.index.hour]).mean().unstack()
            D["ramp"] = nl[18] - nl[14]
            return D
        D = daily(H)
        ev = H[H.index.hour >= 16]
        r = (ev.spread - ev.S).groupby(ev.index.floor("D"))
        D["y"], D["n"] = r.mean(), r.count()
        D = D[np.isfinite(D[list(E_FEATS) + ["y"]]).all(axis=1) & (D.n >= 8)]
        f = self.F[self.F.index.floor("D") == day]
        x = daily(pd.DataFrame({"netload": f.netload, "wind": f.wind}, index=f.index))[list(E_FEATS)].to_numpy(float)
        if len(D) < E_MINN or not np.isfinite(x).all():
            return 0.0
        X, y = D[list(E_FEATS)].to_numpy(float), D.y.to_numpy(float)
        mu, sd = X.mean(0), X.std(0) + 1e-9
        Z = (X - mu) / sd
        b = np.linalg.solve(Z.T @ Z + E_LAM * np.eye(len(E_FEATS)), Z.T @ (y - y.mean()))
        return float(np.clip(((x[0] - mu) / sd) @ b, -E_CAP, E_CAP))


def decide_day(P: Panel, day: pd.Timestamp, lim: dict) -> dict:
    """Every candidate's per-hour side, MW and limits for delivery day `day` from gate-legal inputs only."""
    from bot import strategy_v2rs as rs, strategy_v2rd as rd
    f = P.F[P.F.index.floor("D") == day]
    assert len(f) == 24
    S = P.S(day)
    gate = gate_of(day)
    dhat = P.F.d_hat[P.F.index < day].to_dict()  # bot's D̂ store holds only earlier days at this gate
    da = known_da(day)
    assert not len(da) or da.delivery_utc.max() + pd.Timedelta(hours=1) <= gate
    b, nb = rd.bias(da, gate, dhat)
    if nb < rd.MIN_HOURS or not np.isfinite(b) or abs(b) > rd.MAX_ABS_BIAS:
        b = 0.0
    te = P.c6_edge(day)
    adj = P.e_adj(day)
    n = int(lim.get("max_orders_per_side_per_product") or 1)
    lo, hi = float(lim["price_floor_eur_mwh"]), float(lim["price_cap_eur_mwh"])
    out = {c: [] for c in CANDS}
    for t, r in f.iterrows():
        if t.hour in NIGHT_OFF_UTC:
            continue
        s, ref = float(S[t]), float(r.d_hat + b)
        cap = float(lim[f"max_{'buy' if s > 0 else 'sell'}_mw_per_product"])
        dis = np.sign(r.sstr) != np.sign(s)
        m6 = C6_M if dis and te < C6_BE else 1.0
        sE = s + (adj if t.hour in E_HOURS else 0.0)
        capE = float(lim[f"max_{'buy' if sE > 0 else 'sell'}_mw_per_product"])
        books = {
            "live": (s, 1.0, rs.ladder(s, ref, cap, n, lo, hi)),
            "C6": (s, m6, rs.ladder(s, ref, min(cap, m6 * abs(s) / (2 * K_REAL)), n, lo, hi)),
            "F20": (s, 1.0, rs._tranches(s, ref, min(cap, abs(s) / (2 * K_REAL)), n, lo, hi, rs.OFF) if abs(s) >= F20_S
                    else rs.ladder(s, ref, cap, n, lo, hi)),
            "E": (sE, 1.0, rs.ladder(sE, ref, capE, n, lo, hi)),
        }
        for c, (sc, m, ob) in books.items():
            out[c].append({"h": t.hour, "s": round(sc, 4), "m": m, "side": ob[0][0] if ob else None,
                           "mw": round(sum(o[2] for o in ob), 3), "orders": [[sd, p, v] for sd, p, v in ob]})
    return {"day": str(day.date()), "gate": gate.isoformat(), "limits": lim,
            "inputs": {"spreads_max_utc": str(P.spdf[P.spdf.delivery_utc < gate].delivery_utc.max()),
                       "drift": P.drift(day), "bias": b, "bias_n": nb, "c6_edge28": te, "e_adj": adj},
            "hourly": {"on": f.on.tolist(), "th": f.th.round(4).tolist(), "sstr": f.sstr.round(4).tolist(),
                       "d_hat": f.d_hat.round(4).tolist()},
            **out}


# ---------- settlement ----------
def live_rows() -> dict:
    best = {}
    for r in jl_read(ROOT / "runs/live/pnl.jsonl"):
        if r.get("voided_by") is None and (r["day"] not in best or r["revision"] >= best[r["day"]]["revision"]):
            best[r["day"]] = r
    return best


def settle_day(dec: dict, sp: pd.Series, live: dict | None, curves: Path | None) -> dict:
    from evaluate import clear_book, remove
    day = pd.Timestamp(dec["day"], tz="UTC")
    hrs = [day + pd.Timedelta(hours=h) for h in range(24)]
    spr = {t.hour: float(sp[t]) for t in hrs}
    row = {"day": dec["day"], "settled_logged_utc": now(), "spread": [spr[h] for h in range(24)], "proxy": {}, "reclear": {}}
    for c in CANDS:
        tot = 0.0
        for e in dec[c]:
            q = np.sign(e["s"]) * min(dec["limits"][f"max_{'buy' if e['s'] > 0 else 'sell'}_mw_per_product"],
                                      e["m"] * abs(e["s"]) / (2 * K_REAL))
            tot += q * spr[e["h"]] - 0.02 * q * q
        row["proxy"][c] = tot
    bot = {pd.Timestamp(r["delivery_utc"]).tz_convert("UTC"): r["s_hat"] for r in jl_read(ROOT / "runs/live/v2rb_shat.jsonl")}
    on = np.array(dec["hourly"]["on"]); b = np.array([bot.get(t, np.nan) for t in hrs], float)
    row["parity_max_abs_on"] = float(np.nanmax(np.abs(on - b))) if np.isfinite(b).any() else None  # rebuilt vs bot Ŝ_v2r
    row["live_actual"] = live["pnl_eur"] if live else None
    row["live_actual_strategy"] = live.get("strategy") if live else None
    if curves is not None:
        j = json.loads(curves.read_text())
        cv = {pd.Timestamp(p["delivery_start"]).tz_convert("UTC"): tuple(
            np.asarray(p[k], float) for k in ("price_eur_mwh", "cumulative_supply_mw", "cumulative_demand_mw")) for p in j["products"]}
        import livedata as ld
        _, mk, _ = ld.round_data()
        ours = {}
        for h in (live or {}).get("hours", []):
            ours.setdefault(int(h["hour"]), []).append((h["side"], float(h["price"]), float(h["mw"]), float(h["filled"])))
        for K in K_REALISED:
            res = {}
            for c in CANDS:
                book = {e["h"]: [tuple(o) for o in e["orders"]] for e in dec[c]}
                tot = 0.0
                for t in hrs:
                    if t not in cv or t not in mk:
                        continue
                    lv = ours.get(t.hour, [])
                    net_live = sum(f if sd == "buy" else -f for sd, _, _, f in lv)
                    c0 = remove(cv[t], [(sd, p, mw) for sd, p, mw, _ in lv])
                    ob = book.get(t.hour, [])
                    da, fills = clear_book(c0, ob)
                    net = sum(f if sd == "buy" else -f for (sd, _, _), f in zip(ob, fills))
                    rl = float(mk[t]["settlement_price_eur_mwh"]) + K * net_live - K * net
                    tot += net * (rl - da)
                res[c] = tot
            row["reclear"][str(K)] = res
    return row


# ---------- main ----------
def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true")
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    lock = open(OUT / ".lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        log("another run holds the lock; exit"); return
    api = None if a.offline else Api()
    start_p = OUT / "START"
    start = date.fromisoformat(start_p.read_text().strip()) if start_p.exists() else None
    if api:
        st = api(lambda c: c.get_game_status())
        cur = date.fromisoformat(str(st["current_round"]["delivery_day"]))
        extend_caches(api, cur, start)
    import livedata as ld
    ld.round_data.cache_clear()
    sp = realised_spreads()
    if start is None:  # first run: the first delivery day not settled yet (truly forward), frozen from now on
        assert api, "first run needs the API to fix START"
        full = sp.groupby(sp.index.floor("D")).count()
        settled = set(full[full == 24].index)
        d = pd.Timestamp(cur, tz="UTC")  # the open round's day is never settled
        while d - pd.Timedelta(days=1) not in settled:
            d -= pd.Timedelta(days=1)
        start = d.date()
        start_p.write_text(str(start) + "\n")
        log("START fixed at", start)
    last = pd.Timestamp(max(ld.round_data()[0])[:10], tz="UTC")
    F = update_feats(last)
    P = Panel(F, sp)

    dec_p, set_p = OUT / "decisions.jsonl", OUT / "settled.jsonl"
    decs = {r["day"]: r for r in jl_read(dec_p)}
    settled_rows = {r["day"] for r in jl_read(set_p)}
    for day in [d for d in P.days if d.date() >= start]:
        ds = str(day.date())
        if ds in decs:
            continue
        if stale_feeds(FD / f"feeds_{ds}.json", ds, round_opened()):
            log("skip", ds, "feeds older than its round"); continue
        lim = fetch_limits(api, ds)
        if lim is None:
            continue
        r = decide_day(P, day, lim)
        r["logged_utc"] = now()
        r["settled_at_log"] = bool(sp.reindex([day + pd.Timedelta(hours=h) for h in range(24)]).notna().all())
        jl_append(dec_p, r); decs[ds] = r
        log("decision", ds)
    live = live_rows()
    for ds, dec in sorted(decs.items()):
        if ds in settled_rows:
            continue
        day = pd.Timestamp(ds, tz="UTC")
        if not sp.reindex([day + pd.Timedelta(hours=h) for h in range(24)]).notna().all():
            continue
        cpath = fetch_curves(api, ds)
        if cpath is None and not a.offline:
            continue  # wait for the curves rather than settle without a re-clear
        jl_append(set_p, settle_day(dec, sp, live.get(ds), cpath))
        settled_rows.add(ds)
        log("settled", ds)
    log("done; api calls", api.calls if api else 0, "| decisions", len(decs), "| settled", len(settled_rows))


if __name__ == "__main__":
    main()
