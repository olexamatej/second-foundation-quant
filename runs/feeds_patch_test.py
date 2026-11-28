"""Offline test of bot/run_next.py's feeds fetch: the real GameClient against a localhost stub API (no key, no network).

  .venv/bin/python runs/feeds_patch_test.py [YYYY-MM-DD ...]

The stub serves one historical day: brief (outlook from outlook_hourly), forecasts / outage-notices rows from the
history archive in API JSON shape, empty round data, orders read + PUT. Each scenario sets the feeds behaviour and runs
run_next.play() (and run.play() as the no-feeds reference) with a 20 s deadline, submitting to the stub.
"""

from __future__ import annotations

import json
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "kit"))
sys.path.insert(0, str(ROOT))

from sf_hackathon_client import GameClient  # noqa: E402

import bot.run as run_old  # noqa: E402
import bot.run as run_new  # noqa: E402  (bot/run_next.py, deployed as bot/run.py on 2026-11-28 19:57 UTC)
from bot.features import load_category  # noqa: E402

HIST = next(p for p in (ROOT / "data" / "history").iterdir() if p.is_dir())
RID = "00000000-0000-4000-8000-000000000001"
OUTLOOK_KEYS = [k for k in json.loads((ROOT / "runs/live/diag/brief_r0.json").read_text())["outlook"][0]]

S = {"mode": "ok", "calls": [], "submitted": [], "revision": 0}


def iso(x):
    return x.isoformat() if hasattr(x, "isoformat") else x


def rows_json(df: pd.DataFrame) -> list[dict]:
    return [{k: iso(v) for k, v in r.items()} for r in df.to_dict("records")]


def build_day(day: str, limit_mw: float, n: int) -> dict:
    d0 = pd.Timestamp(day, tz="UTC")
    oh = load_category(HIST, "outlook_hourly")
    o = oh[oh["delivery_day"].astype(str) == day].sort_values("delivery_utc")
    assert len(o) == 24, (day, len(o))
    brief = {
        "version": 1, "voided_by": None, "delivery_day": day, "simulated_gate_at": iso(o["gate_utc"].iloc[0]),
        "products": [iso(t) for t in o["delivery_utc"]],
        "product_ends": [iso(t + pd.Timedelta(hours=1)) for t in o["delivery_utc"]],
        "market_timezone": "UTC", "product_duration_seconds": 3600, "delivery_duration_seconds": 86400,
        "round_interval_seconds": 20,
        "order_constraints": {"max_buy_mw_per_product": limit_mw, "max_sell_mw_per_product": limit_mw,
                              "max_orders_per_side_per_product": n, "price_floor_eur_mwh": -500.0,
                              "price_cap_eur_mwh": 1200.0},
        "outlook": [{k: iso(v) for k, v in r.items()} for r in o[OUTLOOK_KEYS].to_dict("records")],
    }
    fc = load_category(HIST, "forecasts")
    fc = fc[(fc["value_date_utc"] >= d0) & (fc["value_date_utc"] < d0 + pd.Timedelta(days=1))]
    nt = load_category(HIST, "thermal_notices")
    lo, hi = d0 - pd.Timedelta(days=1), d0 + pd.Timedelta(days=1)  # what the patch requests
    hit = nt[(nt["start_utc"] < hi) & (nt["end_utc"] > lo)]["event_id"].unique()
    nt = nt[nt["event_id"].isin(hit)]  # "all eligible revisions when any revision intersects the window"
    return {"brief": brief, "forecasts": rows_json(fc), "notices": rows_json(nt)}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code: int, body: dict, headers: dict | None = None):
        b = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        u = urlsplit(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        S["calls"].append((round(time.monotonic(), 3), u.path, q))
        D, mode = S["day"], S["mode"]
        if u.path == "/api/game/data":
            return self._send(200, {"market": []})
        if u.path == "/api/game/brief":
            return self._send(200, D["brief"])
        if u.path == "/api/game/orders":
            return self._send(200, {"revision": S["revision"], "orders": []})
        if u.path in ("/api/game/forecasts", "/api/game/outage-notices"):
            notices = u.path.endswith("notices")
            if mode == "error500" or (mode == "notices500" and notices):
                return self._send(500, {"error": {"code": "internal", "message": "boom"}})
            if mode == "notready":
                return self._send(409, {"error": {"code": "feed_not_ready", "message": "wait"}}, {"Retry-After": "1"})
            if mode == "hang":
                time.sleep(30)
            if mode == "slow":
                time.sleep(1.5)  # under the 2 s client timeout, 3 s for both
            if mode == "badjson":
                return self._send(200, {"nope": 1})
            return self._send(200, {"rows": D["notices" if notices else "forecasts"], "days": []})
        return self._send(404, {"error": {"code": "not_found"}})

    def do_PUT(self):
        n = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(n))
        S["revision"] += 1
        S["submitted"].append(body)
        return self._send(200, {"revision": S["revision"]})


def play(mod, client, spreads, deadline_s=20.0):
    now = datetime.now(timezone.utc)
    rnd = {"id": RID, "submission_deadline": now + timedelta(seconds=deadline_s)}
    status = {"server_time": now}
    S["calls"].clear()
    t = time.monotonic()
    _, row = mod.play(client, rnd, status, spreads, dry=False)
    row["wall_s"] = round(time.monotonic() - t, 2)
    row["book"] = S["submitted"][-1]["orders"] if S["submitted"] and "revision" in row else None
    row["feed_calls"] = sum(1 for c in S["calls"] if "forecasts" in c[1] or "notices" in c[1])
    row["market_calls"] = sum(1 for c in S["calls"] if c[1] != "/api/game/orders")
    return row


def valid(book, lim) -> list[str]:
    errs, per = [], {}
    for o in book:
        k = (o["delivery_start"] if "delivery_start" in o else o.get("delivery_utc"), o["side"])
        per.setdefault(k, []).append(o)
        if not lim["price_floor_eur_mwh"] <= o["price_eur_mwh"] <= lim["price_cap_eur_mwh"]:
            errs.append(f"price {o}")
    for k, os_ in per.items():
        if len(os_) > lim["max_orders_per_side_per_product"]:
            errs.append(f"count {k}")
        if sum(o["volume_mw"] for o in os_) > lim[f"max_{k[1]}_mw_per_product"] + 1e-9:
            errs.append(f"mw {k}")
    return errs


def main():
    days = sys.argv[1:] or ["2024-12-10", "2024-11-14", "2024-06-20"]
    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    srv.handle_error = lambda *a: None  # broken pipes from requests the client abandoned
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_address[1]}"
    spreads_all = run_old.load_history(ROOT / "data" / "history")
    out = []
    with GameClient(url, "offline-test-key", timeout=2.0, max_retries=1, max_retry_delay=1.0) as client:
        for day in days:
            for limit, n in ((20.0, 1), (180.0, 10)):
                S["day"] = build_day(day, limit, n)
                lim = S["day"]["brief"]["order_constraints"]
                gate = pd.Timestamp(S["day"]["brief"]["simulated_gate_at"])
                spreads = spreads_all[spreads_all["delivery_utc"] + pd.Timedelta(hours=1) <= gate]
                res = {}
                for name, mod, mode in [("old", run_old, "ok"), ("feeds", run_new, "ok"), ("feeds_warm", run_new, "ok"),
                                        ("err500", run_new, "error500"), ("notices500", run_new, "notices500"),
                                        ("notready", run_new, "notready"), ("badjson", run_new, "badjson"),
                                        ("slow", run_new, "slow"), ("hang", run_new, "hang"),
                                        ("hang_timer", run_new, "hang"), ("after_timer", run_new, "ok"),
                                        ("tight_8s", run_new, "ok")]:
                    S["mode"] = mode
                    run_new.FEEDS_MAX_S = 1.0 if name == "hang_timer" else 6.0  # exercise the SIGALRM cut
                    r = play(mod, client, spreads, 8.0 if name == "tight_8s" else 20.0)
                    res[name] = r
                    errs = valid(r["book"] or [], lim) if r["book"] is not None else ["NOT SUBMITTED"]
                    print(f"{day} {limit:>5g}MW n={n:<2} {name:<10} n={r['n_orders']:>3} net={r['net_mw']:+8.1f} "
                          f"decide_s={r['decide_s']:>5} wall={r['wall_s']:>5}s feeds={r.get('feeds', '-'):>10} "
                          f"feeds_s={r.get('feeds_s', '-')} feed_calls={r['feed_calls']} market_calls={r['market_calls']} "
                          f"valid={'OK' if not errs else errs[:3]} err={r['error'][:110]!r}")
                key = lambda b: json.dumps(sorted(b or [], key=lambda o: (o['delivery_utc'], o['side'], o['price_eur_mwh'])))  # noqa: E731
                same_nofeeds = all(key(res[k]["book"]) == key(res["old"]["book"]) for k in
                                   ("err500", "notices500", "notready", "badjson", "hang", "hang_timer", "tight_8s"))
                po = {(o["delivery_utc"], o["side"]) for o in res["old"]["book"]}
                pf = {(o["delivery_utc"], o["side"]) for o in res["feeds"]["book"]}
                changed = sum(1 for p in {k[0] for k in po | pf} if
                              sorted((o["side"], o["price_eur_mwh"], o["volume_mw"]) for o in res["old"]["book"] if o["delivery_utc"] == p)
                              != sorted((o["side"], o["price_eur_mwh"], o["volume_mw"]) for o in res["feeds"]["book"] if o["delivery_utc"] == p))
                flips = len({k[0] for k in po} ^ {k[0] for k in pf}) + sum(1 for k in po if (k[0], "buy" if k[1] == "sell" else "sell") in pf)
                diff = key(res["feeds"]["book"]) != key(res["old"]["book"])
                print(f"  -> feeds book differs from old: {diff}; every failure mode == old book: {same_nofeeds}; "
                      f"feeds == feeds_warm: {key(res['feeds']['book']) == key(res['feeds_warm']['book'])}; "
                      f"slow == feeds: {key(res['slow']['book']) == key(res['feeds']['book'])}; after_timer == feeds: "
                      f"{key(res['after_timer']['book']) == key(res['feeds']['book'])}; products changed {changed}/24, side flips {flips}")
                out.append({"day": day, "limit": limit, "n": n, "diff": diff, "fallback_same": same_nofeeds,
                            "rows": {k: {kk: v for kk, v in r.items() if kk != "book"} for k, r in res.items()}})
    (ROOT / "runs" / "feeds_patch_test.json").write_text(json.dumps(out, indent=1, default=str))
    srv.shutdown()


if __name__ == "__main__":
    main()
