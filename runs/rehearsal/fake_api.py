"""Offline fake of the SF game API for rehearsing phase transitions (no network, no key).

FakeGame is an httpx.MockTransport handler. Plug it into the REAL kit client, so the bot sees exactly the
GameClient interface and decoding (tz-aware datetimes, date fields, APIError, kit retries):

    game = FakeGame(phases=[Phase(60, 20, 1, 1), Phase(30, 60, 10, 3)], prep_s=4.2)
    client = GameClient("http://fake.invalid", "offline", transport=httpx.MockTransport(game), ...)

What it simulates (from kit/03_competition-start.md, kit/04_client-guide.md and the live status/brief dumps):
  * Rounds on the real wall clock. Round i starts when round i-1's deadline passes; deadline = starts_at + interval.
    Brief preparation counts toward the round: state "preparing" for prep_s (live: opened_at − starts_at = 4.2 s,
    research/scripts/live_impact/cache/status.json), then "open" until the deadline. After the last round the game
    is "finished".
  * Limits are set per round at its start (Phase): brief order_constraints and status current_round.order_limits.
  * Brief in the live shape (runs/live/diag/brief_r0.json): delivery_day, simulated_gate_at, products,
    product_ends, outlook, order_constraints. Historical days from data/history shifted by SHIFT (366 d), so fake
    days are Jan 2025 like the live game, every live day shares one v2 fit (cutoff = archive end) as in production.
  * Feeds: /api/game/forecasts (value_date in window), /api/game/outage-notices (all revisions of events with any
    revision intersecting the window), /api/game/data (market rows D-2 released, D-1 before the gate).
  * Per-key request limits as token buckets: combined 10/s (burst 20), market reads 5/s (burst 10),
    writes 1/s (burst 2). Over limit → 429 rate_limited with Retry-After. Market = brief, data, feeds, results.
  * PUT /api/game/orders validation like the server docs: open round and before deadline (409 round_closed),
    expected_revision (409 revision_conflict), submission_id idempotency, 60 accepted books per round
    (429 submission_limit_reached), products of the round only, side, price within [floor, cap] inclusive,
    volume > 0, per product and side: count ≤ max_orders and MW sum ≤ max MW (no tolerance). 422 on violation.
Everything is logged in self.log (requests) and self.books (accepted / rejected submissions).
"""

from __future__ import annotations

import json
import random
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
HIST = next(p for p in (ROOT / "data" / "history").iterdir() if p.is_dir())
SHIFT = pd.Timedelta(days=366)  # 2024-01-xx -> 2025-01-xx
OUTLOOK_KEYS = list(json.loads((ROOT / "runs/live/diag/brief_r0.json").read_text())["outlook"][0])
MARKET = {"/api/game/brief", "/api/game/data", "/api/game/forecasts", "/api/game/outage-notices",
          "/api/game/day-ahead-curves", "/api/game/results", "/api/game/team-results", "/api/game/score",
          "/api/game/leaderboard"}


def ts(x) -> str:
    return str(pd.Timestamp(x).tz_convert("UTC"))  # "2025-01-01 00:00:00+00:00", the live wire format


@dataclass
class Phase:
    interval_s: float
    limit_mw: float
    max_orders: int
    n_rounds: int


@dataclass
class Bucket:
    rate: float
    burst: float
    tokens: float = -1.0
    t: float = field(default_factory=time.monotonic)

    def take(self) -> float:
        """0 if a token was taken, else seconds until one is available."""
        now = time.monotonic()
        if self.tokens < 0:
            self.tokens = self.burst
        self.tokens = min(self.burst, self.tokens + (now - self.t) * self.rate)
        self.t = now
        if self.tokens >= 1:
            self.tokens -= 1
            return 0.0
        return (1 - self.tokens) / self.rate


class History:
    """Shifted historical days in API shape (loaded once, before the game clock starts)."""

    def __init__(self, first_hist_day: str, n_days: int):
        from bot.features import load_category

        d0 = pd.Timestamp(first_hist_day, tz="UTC")
        lo, hi = d0 - pd.Timedelta(days=4), d0 + pd.Timedelta(days=n_days + 2)
        oh = load_category(HIST, "outlook_hourly")
        self.outlook = oh[(oh["delivery_utc"] >= lo) & (oh["delivery_utc"] < hi)].copy()
        ph = load_category(HIST, "prices_hourly")
        self.prices = ph[(ph["delivery_utc"] >= lo) & (ph["delivery_utc"] < hi)].copy()
        fc = load_category(HIST, "forecasts")
        self.fc = fc[(fc["value_date_utc"] >= lo) & (fc["value_date_utc"] < hi)].copy()
        self.nt = load_category(HIST, "thermal_notices").copy()
        for df, cols in ((self.outlook, ["delivery_utc", "gate_utc"]), (self.prices, ["delivery_utc", "gate_utc"]),
                         (self.fc, ["create_date_utc", "value_date_utc"]),
                         (self.nt, ["published_utc", "start_utc", "end_utc"])):
            for c in cols:
                df[c] = df[c] + SHIFT
        self.days = [(d0 + SHIFT + pd.Timedelta(days=i)) for i in range(n_days)]
        self._fc_cache: dict[tuple, list] = {}

    def brief(self, day: pd.Timestamp, ph: Phase) -> dict:
        o = self.outlook[(self.outlook["delivery_utc"] >= day)
                         & (self.outlook["delivery_utc"] < day + pd.Timedelta(days=1))].sort_values("delivery_utc")
        assert len(o) == 24, (day, len(o))
        out = []
        for r in o.to_dict("records"):
            row = {k: (ts(r[k]) if k == "delivery_utc" else r[k]) for k in OUTLOOK_KEYS}
            out.append(row)
        return {
            "version": 1, "voided_by": None, "delivery_day": str(day.date()),
            "simulated_gate_at": ts(o["gate_utc"].iloc[0]),
            "products": [ts(t) for t in o["delivery_utc"]],
            "product_ends": [ts(t + pd.Timedelta(hours=1)) for t in o["delivery_utc"]],
            "market_timezone": "UTC", "product_duration_seconds": 3600, "delivery_duration_seconds": 900,
            "round_interval_seconds": int(ph.interval_s),
            "order_constraints": {"max_buy_mw_per_product": float(ph.limit_mw),
                                  "max_sell_mw_per_product": float(ph.limit_mw),
                                  "max_orders_per_side_per_product": int(ph.max_orders),
                                  "price_floor_eur_mwh": -500.0, "price_cap_eur_mwh": 1200.0},
            "outlook": out,
        }

    def forecasts(self, lo: pd.Timestamp, hi: pd.Timestamp) -> list[dict]:
        key = (lo, hi)
        if key not in self._fc_cache:
            f = self.fc[(self.fc["value_date_utc"] >= lo) & (self.fc["value_date_utc"] < hi)]
            self._fc_cache[key] = [{"technology": a, "forecaster": b, "create_date_utc": ts(c),
                                    "value_date_utc": ts(d), "value_mw": float(e)}
                                   for a, b, c, d, e in f[["technology", "forecaster", "create_date_utc",
                                                           "value_date_utc", "value_mw"]].itertuples(index=False)]
        return self._fc_cache[key]

    def notices(self, lo: pd.Timestamp, hi: pd.Timestamp) -> list[dict]:
        hit = self.nt[(self.nt["start_utc"] < hi) & (self.nt["end_utc"] > lo)]["event_id"].unique()
        n = self.nt[self.nt["event_id"].isin(hit)]
        return [{k: (ts(v) if k.endswith("_utc") else v.item() if hasattr(v, "item") else v) for k, v in r.items()}
                for r in n.to_dict("records")]

    def market(self, day: pd.Timestamp) -> dict:
        gate = day - pd.Timedelta(hours=12)
        p = self.prices[(self.prices["delivery_utc"] >= day - pd.Timedelta(days=2)) & (self.prices["delivery_utc"] < day)]
        rows = []
        for r in p.itertuples(index=False):
            avail = r.delivery_utc + pd.Timedelta(hours=1) <= gate
            rows.append({"delivery_start": ts(r.delivery_utc), "delivery_end": ts(r.delivery_utc + pd.Timedelta(hours=1)),
                         "day_ahead_price_eur_mwh": float(r.day_ahead_price_eur_mwh),
                         "settlement_price_eur_mwh": float(r.realised_price_eur_mwh) if avail else None,
                         "spread_eur_mwh": float(r.spread_eur_mwh) if avail else None,
                         "day_ahead_volume_mw": float(r.day_ahead_volume_mw), "realised_available": bool(avail)})
        return {"schema_version": 1, "market_timezone": "UTC", "market": rows, "outlook": [],
                "realised_fundamentals": [], "own_results": [], "days": []}


class FakeGame:
    def __init__(self, phases: list[Phase], hist: History, prep_s: float = 4.2, latency_s: tuple = (0.03, 0.12),
                 start_in_s: float = 1.0, seed: int = 0):
        self.hist, self.prep_s, self.latency = hist, prep_s, latency_s
        self.rng = random.Random(seed)
        self.lock = threading.Lock()
        self.buckets = {"combined": Bucket(10, 20), "market": Bucket(5, 10), "write": Bucket(1, 2)}
        self.inflight = 0
        self.max_inflight = 0
        t = datetime.now(timezone.utc) + timedelta(seconds=start_in_s)
        self.rounds = []
        i = 0
        for ph in phases:
            for _ in range(ph.n_rounds):
                self.rounds.append({"id": str(uuid.uuid4()), "number": i + 1, "phase": ph, "starts_at": t,
                                    "opened_at": t + timedelta(seconds=prep_s),
                                    "deadline": t + timedelta(seconds=ph.interval_s),
                                    "day": hist.days[i], "revision": 0, "accepted": 0, "subs": {}, "book": []})
                t += timedelta(seconds=ph.interval_s)
                i += 1
        self.end = t
        self.log: list[dict] = []   # every request
        self.books: list[dict] = []  # every PUT outcome

    # ---- clock -------------------------------------------------------------------------------------------
    def current(self, now: datetime):
        for r in self.rounds:
            if r["starts_at"] <= now < r["deadline"]:
                return r
        return None

    def by_id(self, rid: str):
        return next((r for r in self.rounds if r["id"] == rid), None)

    # ---- transport ---------------------------------------------------------------------------------------
    def __call__(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        with self.lock:
            self.inflight += 1
            self.max_inflight = max(self.max_inflight, self.inflight)
        try:
            time.sleep(self.rng.uniform(*self.latency))
            now = datetime.now(timezone.utc)
            cats = ["combined"] + (["write"] if request.method == "PUT" else ["market"] if path in MARKET else [])
            with self.lock:
                wait = 0.0
                for c in cats:  # check all first, take only when all have a token
                    b = self.buckets[c]
                    b.tokens = min(b.burst, (b.burst if b.tokens < 0 else b.tokens) + (time.monotonic() - b.t) * b.rate)
                    b.t = time.monotonic()
                    if b.tokens < 1:
                        wait = max(wait, (1 - b.tokens) / b.rate)
                if wait == 0:
                    for c in cats:
                        self.buckets[c].tokens -= 1
            entry = {"t": time.monotonic(), "utc": now, "method": request.method, "path": path,
                     "cats": cats, "who": request.headers.get("X-Who", "bot")}
            if wait > 0:
                entry["status"] = 429
                self.log.append(entry)
                return self._err(429, "rate_limited", "Too many requests", {"Retry-After": f"{wait:.3f}"})
            resp = self._route(request, path, now)
            entry["status"] = resp.status_code
            entry["bytes_in"] = len(request.content or b"")
            self.log.append(entry)
            return resp
        finally:
            with self.lock:
                self.inflight -= 1

    def _json(self, code: int, body: dict, headers: dict | None = None) -> httpx.Response:
        return httpx.Response(code, content=json.dumps(body).encode(), headers={"Content-Type": "application/json",
                                                                                **(headers or {})})

    def _err(self, code: int, err: str, msg: str, headers: dict | None = None, details: dict | None = None):
        return self._json(code, {"detail": {"code": err, "message": msg, **(details or {})}}, headers)

    def _round_view(self, r: dict, now: datetime) -> dict:
        ph = r["phase"]
        state = "preparing" if now < r["opened_at"] else "open"
        return {"id": r["id"], "number": r["number"], "state": state, "delivery_day": str(r["day"].date()),
                "starts_at": str(r["starts_at"]), "opened_at": str(r["opened_at"]) if state == "open" else None,
                "submission_deadline": str(r["deadline"]), "closed_at": None, "settled_at": None, "voided_by": None,
                "round_interval_seconds": int(ph.interval_s),
                "order_limits": {"max_buy_mw_per_product": float(ph.limit_mw),
                                 "max_sell_mw_per_product": float(ph.limit_mw),
                                 "max_orders_per_side_per_product": int(ph.max_orders)}}

    def _route(self, request: httpx.Request, path: str, now: datetime) -> httpx.Response:
        q = dict(request.url.params)
        if path == "/api/team":
            return self._json(200, {"name": "rehearsal"})
        if path == "/api/game/status":
            r = self.current(now)
            state = "finished" if now >= self.end else "running"
            return self._json(200, {"server_time": str(now), "game": {"id": "fake", "state": state,
                                                                      "history_revision": 0},
                                    "current_round": self._round_view(r, now) if r else None})
        cur = self.current(now)
        if path == "/api/game/data":
            if cur is None:
                return self._json(200, {"market": []})
            return self._json(200, self.hist.market(cur["day"]))
        if path in ("/api/game/forecasts", "/api/game/outage-notices"):
            lo, hi = pd.Timestamp(q["delivery_from"], tz="UTC"), pd.Timestamp(q["delivery_to"], tz="UTC")
            if (hi - lo).days > 3:
                return self._err(422, "window_too_large", "at most three dates")
            rows = self.hist.forecasts(lo, hi) if path.endswith("forecasts") else self.hist.notices(lo, hi)
            return self._json(200, {"rows": rows, "days": []})
        r = self.by_id(q.get("round_id", ""))
        if path == "/api/game/brief":
            if r is None:
                return self._err(404, "not_found", "round")
            if now < r["opened_at"]:
                return self._err(409, "round_not_ready", "brief preparing", {"Retry-After": "1"})
            return self._json(200, self.hist.brief(r["day"], r["phase"]))
        if path == "/api/game/orders" and request.method == "GET":
            if r is None:
                return self._err(404, "not_found", "round")
            return self._json(200, {"round_id": r["id"], "revision": r["revision"], "orders": r["book"]})
        if path == "/api/game/orders" and request.method == "PUT":
            return self._put(r, request, now)
        return self._err(404, "not_found", path)

    def _put(self, r, request: httpx.Request, now: datetime) -> httpx.Response:
        raw = request.content or b""
        rec = {"round": r["number"] if r else None, "utc": now, "bytes": len(raw), "status": None, "why": ""}
        self.books.append(rec)

        def fail(code, err, why):
            rec.update(status=code, why=why)
            return self._err(code, err, why)

        if r is None:
            return fail(404, "not_found", "round")
        rec["to_deadline_s"] = (r["deadline"] - now).total_seconds()
        if now >= r["deadline"] or now < r["opened_at"]:
            return fail(409, "round_closed", "round not open")
        body = json.loads(raw)
        sid = body["submission_id"]
        if sid in r["subs"]:
            if r["subs"][sid]["payload"] == raw:
                rec.update(status=200, why="idempotent replay")
                return self._json(200, r["subs"][sid]["receipt"])
            return fail(409, "submission_id_conflict", "same id, different payload")
        if body["expected_revision"] != r["revision"]:
            return fail(409, "revision_conflict", f"expected {body['expected_revision']} != {r['revision']}")
        if r["accepted"] >= 60:
            return fail(429, "submission_limit_reached", "60 books")
        ph = r["phase"]
        products = {pd.Timestamp(p) for p in self.hist.brief(r["day"], ph)["products"]}
        per: dict = {}
        for o in body["orders"]:
            t = pd.Timestamp(o["delivery_utc"])
            if t.tzinfo is None or t not in products:
                return fail(422, "validation_error", f"unknown product {o['delivery_utc']}")
            if o["side"] not in ("buy", "sell"):
                return fail(422, "validation_error", "side")
            if not -500.0 <= o["price_eur_mwh"] <= 1200.0:
                return fail(422, "validation_error", f"price {o['price_eur_mwh']}")
            if not o["volume_mw"] > 0:
                return fail(422, "validation_error", f"volume {o['volume_mw']}")
            k = (t, o["side"])
            n, s = per.get(k, (0, 0.0))
            per[k] = (n + 1, s + o["volume_mw"])
        for (t, side), (n, s) in per.items():
            if n > ph.max_orders:
                return fail(422, "validation_error", f"{n} orders {side} {t} > {ph.max_orders}")
            if s > ph.limit_mw:
                return fail(422, "validation_error", f"{s!r} MW {side} {t} > {ph.limit_mw}")
        r["revision"] += 1
        r["accepted"] += 1
        r["book"] = body["orders"]
        receipt = {"revision": r["revision"], "submission_id": sid, "order_count": len(body["orders"]),
                   "accepted_at": str(now)}
        r["subs"][sid] = {"payload": raw, "receipt": receipt}
        rec.update(status=200, n=len(body["orders"]),
                   max_count=max((n for n, _ in per.values()), default=0),
                   max_mw=max((s for _, s in per.values()), default=0.0),
                   min_slack_mw=min((ph.limit_mw - s for _, s in per.values()), default=None),
                   limit_mw=ph.limit_mw, max_orders=ph.max_orders, interval_s=ph.interval_s)
        return self._json(200, receipt)


def neighbours(client_factory, stop: threading.Event, kind: str = "live") -> threading.Thread:
    """Other users of the same key, as running tonight: bot/pnl_watch.py (team-results every ~1 s while catching
    up, score+leaderboard every 120 s) and research/scripts/live_impact/fetch.py (status + curves/data every 0.3 s)."""

    def loop():
        c = client_factory("neighbour")
        i = 0
        while not stop.is_set():
            try:
                if i % 3 == 0:
                    c.get_game_status()
                else:
                    c.get_round_data()
            except Exception:
                pass
            i += 1
            time.sleep(0.3)

    th = threading.Thread(target=loop, daemon=True)
    th.start()
    return th
