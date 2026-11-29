"""Synthetic tests for bot/watchdog.py. Run: python3 bot/test_watchdog.py"""
from datetime import datetime, timedelta, timezone

from watchdog import check, check_board, check_bot, check_pnl, check_services, round_seconds, step

UTC = timezone.utc
EVE = datetime(2026, 11, 28, 20, 0, 0, tzinfo=UTC)    # 21:00 CET
NIGHT = datetime(2026, 11, 28, 23, 10, 0, tzinfo=UTC)  # 00:10 CET
MORNING = datetime(2026, 11, 29, 4, 0, 0, tzinfo=UTC)  # 05:00 CET


def row(ts, **kw):
    r = {"round": "x", "error": "", "day": "2025-01-20", "n_orders": 24, "net_mw": 100.0,
         "decide_s": 0.1, "revision": 1, "utc": ts.isoformat(timespec="seconds")}
    r.update(kw)
    return r


def pnl(vals):
    return [{"day": f"d{i}", "pnl_eur": v} for i, v in enumerate(vals)]


def board(now, ranks):
    return [{"utc": (now - timedelta(minutes=2 * (len(ranks) - i))).isoformat(), "rank": r, "as_of": "x"}
            for i, r in enumerate(ranks)]


def test_round_seconds():
    assert round_seconds(EVE) == 60
    assert round_seconds(datetime(2026, 11, 28, 22, 59, tzinfo=UTC)) == 60   # 23:59 CET
    assert round_seconds(datetime(2026, 11, 28, 23, 0, tzinfo=UTC)) == 30    # 00:00 CET
    assert round_seconds(datetime(2026, 11, 29, 2, 59, tzinfo=UTC)) == 30    # 03:59 CET
    assert round_seconds(datetime(2026, 11, 29, 3, 0, tzinfo=UTC)) == 20     # 04:00 CET


def test_services():
    assert check_services({"sf-bot": "active", "sf-pnl": "active"}) == {}
    assert set(check_services({"sf-bot": "failed", "sf-pnl": "inactive"})) == {"service_sf-bot", "service_sf-pnl"}


def test_bot_healthy_and_errors():
    assert check_bot([row(EVE - timedelta(seconds=20))], EVE) == {}
    assert set(check_bot([row(EVE, error="feeds: boom; ")], EVE)) == {"bot_error"}
    assert set(check_bot([row(EVE, error="submit 409 conflict; ", revision=None)], EVE)) == \
        {"bot_error", "submit_rejected", "no_revision"}
    assert "zero_orders" in check_bot([row(EVE, n_orders=0)], EVE)
    assert "no_revision" in check_bot([row(EVE, revision=None, dry_run=True)], EVE)
    assert "bot_no_rows" in check_bot([], EVE)


def test_stale():
    assert "stale" not in check_bot([row(EVE - timedelta(seconds=149))], EVE)       # 2.5 x 60
    assert "stale" in check_bot([row(EVE - timedelta(seconds=151))], EVE)
    assert "stale" not in check_bot([row(NIGHT - timedelta(seconds=74), n_orders=200)], NIGHT)  # 2.5 x 30
    assert "stale" in check_bot([row(NIGHT - timedelta(seconds=76), n_orders=200)], NIGHT)
    assert "stale" in check_bot([row(MORNING - timedelta(seconds=51), n_orders=200)], MORNING)  # 2.5 x 20


def test_orders_limit():
    assert "orders_limit" not in check_bot([row(EVE, n_orders=24)], EVE)
    assert "orders_limit" in check_bot([row(EVE, n_orders=60)], EVE)
    at_0003 = datetime(2026, 11, 28, 23, 3, tzinfo=UTC)
    assert "orders_limit" not in check_bot([row(at_0003, n_orders=24)], at_0003)    # grace until 00:05 CET
    assert "orders_limit" in check_bot([row(NIGHT, n_orders=24)], NIGHT)
    assert "orders_limit" not in check_bot([row(NIGHT, n_orders=240)], NIGHT)
    assert "orders_limit" in check_bot([row(MORNING, n_orders=12)], MORNING)


def test_pnl():
    base = [1000, -800, 1200, 900, -700, 1100, 1000, 950, 1050, 1000]
    assert check_pnl(pnl(base + [-2000])) == {}
    assert "pnl_drop" in check_pnl(pnl(base + [-3100]))          # median |pnl| 1000
    assert "pnl_drop" not in check_pnl(pnl(base[:5] + [-9000]))   # too few rounds
    assert "pnl_sum10" in check_pnl(pnl([500] * 9 + [-4600]))
    assert "pnl_sum10" not in check_pnl(pnl([500] * 9 + [-4400]))


def nightly(vals, fills=None, start=NIGHT):
    fills = fills or [0.8] * len(vals)
    return [{"day": f"d{i}", "pnl_eur": v, "fill_rate": f,
             "submitted_utc": (start + timedelta(seconds=30 * i)).isoformat()} for i, (v, f) in enumerate(zip(vals, fills))]


def test_night_sum20_and_low_fill():
    assert check_pnl(nightly([1000] * 20)) == {}
    bad = nightly([-1000] * 20)                                  # sum -20000 < -3 x 1000 x 4.47 = -13416
    assert "pnl_sum20" in check_pnl(bad)
    assert "pnl_sum20" not in check_pnl(nightly([-1000] * 19))   # needs 20 night rounds
    eve = [dict(r, submitted_utc=EVE.isoformat()) for r in bad]
    assert "pnl_sum20" not in check_pnl(eve)                     # pre-midnight rounds ignored
    assert "pnl_sum20" not in check_pnl(nightly([-1000] * 6 + [2000] * 14))
    assert "low_fill" in check_pnl(nightly([100] * 5, [0.2, 0.1, 0.0, 0.29, 0.2]))
    assert "low_fill" not in check_pnl(nightly([100] * 5, [0.2, 0.1, 0.35, 0.29, 0.2]))
    assert "low_fill" not in check_pnl(nightly([100] * 4, [0.1] * 4))


def test_board():
    assert check_board(board(EVE, [1, 1, 2, 2]), EVE) == {}
    assert "rank_drop" in check_board(board(EVE, [1, 2, 3]), EVE)
    old = [{"utc": (EVE - timedelta(hours=2)).isoformat(), "rank": 1}]
    assert check_board(old + board(EVE, [3, 3]), EVE) == {}       # best older than 1 h ignored


def test_step_dedup_and_resolve():
    s, out = step({}, {"stale": "a"}, 0)
    assert out == ["ALERT stale a"]
    s, out = step(s, {"stale": "b"}, 100)
    assert out == []
    s, out = step(s, {"stale": "c"}, 300)
    assert out == ["ALERT stale c"]
    s, out = step(s, {}, 310)
    assert out == ["OK resolved stale"] and s == {}


def test_check_combines():
    ok = {"sf-bot": "active", "sf-pnl": "active"}
    assert check([row(EVE)], pnl([1000] * 12), board(EVE, [1, 1]), ok, EVE) == {}


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
