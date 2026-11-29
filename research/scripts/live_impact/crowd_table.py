"""Hourly table of team net flow, own position, realised spread and S-hat from the GET-only cache.

Other teams' flow comes from the released DA curves (teams.team_orders with single orders up to 180 MW), our own
position from round-data own_results, so nothing here needs the VM dashboard. `refresh` GETs newly released curves
and round data; `table` builds one row per delivery hour (flow per day cached as cache/flow_<day>.json).

Run: SF_HACKATHON_API_KEY=... uv run python research/scripts/live_impact/crowd_table.py [s_hat.jsonl ...]
"""
from __future__ import annotations

import json
import os
import sys
import time
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
LI = ROOT / "research" / "scripts" / "live_impact"
CACHE = ROOT / "research" / "live_impact" / "cache"
LIVE = ROOT / "runs" / "live"
MAX_STEP_MW = 180.001  # largest single team order (teams.py assumed 20)


def day_flow(curves: dict, load: dict[str, float], cap_bias: dict[int, float]) -> dict[str, float]:
    """Net filled team flow (all teams, MW, + = buy) per delivery_start for one released day."""
    sys.path[:0] = [str(LI), str(ROOT)] if str(LI) not in sys.path else []
    import teams

    prods = [p for p in curves["products"] if p["delivery_start"] in load]
    if not prods:
        return {}
    orders = teams.team_orders(prods, load, cap_bias, max_step=MAX_STEP_MW)
    f = teams.flows(prods, orders)
    return dict(zip(f.delivery_start, (f.buy_filled - f.sell_filled + f.buy_cap_est).astype(float)))


def _shat(paths: list[Path]) -> pd.Series:
    rows = {}
    for p in paths:
        try:
            for line in p.read_text().splitlines():
                try:
                    r = json.loads(line)
                    rows[pd.Timestamp(r["delivery_utc"]).tz_convert("UTC")] = float(r["s_hat"])
                except Exception:
                    continue
        except Exception:
            continue
    return pd.Series(rows, dtype=float)


def _cap_bias() -> dict[int, float]:
    fn = CACHE / "cap_bias.json"
    if fn.exists():
        return {int(h): v for h, v in json.loads(fn.read_text()).items()}
    sys.path[:0] = [str(LI), str(ROOT)]
    import analyze

    cb = analyze.cap_bias()
    fn.write_text(json.dumps({str(h): float(v) for h, v in cb.items()}))
    return {int(h): float(v) for h, v in cb.items()}


def table(shat_paths: list[Path], cache: Path = CACHE) -> pd.DataFrame:
    """Hourly table from the GET cache: d, hr, S, da, own, flow, others, s_hat (flow per day cached as flow_<day>.json)."""
    mk, ol, own = {}, {}, {}
    for f in sorted(cache.glob("data_*.json")):
        d = json.loads(f.read_text())
        for r in d["market"]:
            if r.get("realised_available") or r["delivery_start"] not in mk:
                mk[r["delivery_start"]] = r
        for r in d["outlook"]:
            ol[r["delivery_start"]] = float(np.mean([r[f"load_forecaster_{i}"] for i in range(1, 5)]))
        for r in d["own_results"]:
            own[r["delivery_start"]] = float(r.get("net_energy_mwh") or 0.0)
    cb = _cap_bias()
    flow = {}
    for f in sorted(cache.glob("curves_*.json")):
        ff = cache / f"flow_{f.stem[7:]}.json"
        if ff.exists():
            flow.update(json.loads(ff.read_text()))
            continue
        cv = json.loads(f.read_text())
        if not (cv.get("days") or [{}])[0].get("available"):
            continue
        fl = day_flow(cv, ol, cb)
        if len(fl) == 24:
            ff.write_text(json.dumps(fl))
        flow.update(fl)
    sh = _shat(shat_paths)
    rows = []
    for t, f in flow.items():
        ts = pd.Timestamp(t).tz_convert("UTC")
        m = mk.get(t, {})
        s = (m["settlement_price_eur_mwh"] - m["day_ahead_price_eur_mwh"]) if m.get("realised_available") else np.nan
        o = own.get(t, 0.0)
        rows.append({"t": ts, "d": str(ts.date()), "hr": ts.hour, "S": s, "da": m.get("day_ahead_price_eur_mwh", np.nan),
                     "own": o, "flow": f, "others": f - o, "s_hat": sh.get(ts, np.nan)})
    return pd.DataFrame(rows).sort_values("t", ignore_index=True)


def gap_windows(starts: list[date], until: date) -> list[date]:
    """Start days of the 3-day round-data windows needed to cover every uncached day up to `until`.

    Each cached window covers its start day and the two after it. Days before the first cached window are not ours
    to fill. Without this, a refresh after a pause of more than six game days left a hole in the table.
    """
    if not starts:
        return []
    covered = {s + timedelta(days=i) for s in starts for i in range(3)}
    out, d = [], min(starts)
    while d <= until:
        if d in covered:
            d += timedelta(days=1)
        else:
            out.append(d)
            d += timedelta(days=3)
    return out


def refresh(client, cache: Path = CACHE) -> str | None:
    """GET the newest released curves and the round data around them. Returns the newest curve day in the cache."""
    have = sorted(f.stem[7:] for f in cache.glob("curves_*.json"))
    d = date.fromisoformat(have[-1]) + timedelta(days=1) if have else date(2025, 1, 1)
    for _ in range(40):
        cv = client.get_day_ahead_curves(delivery_from=d, delivery_to=d + timedelta(days=1))
        days = cv.get("days") or []
        if not days or not days[0].get("available") or not cv.get("products"):
            break
        (cache / f"curves_{d}.json").write_text(json.dumps(cv, default=str))
        d += timedelta(days=1)
    last = d - timedelta(days=1)
    starts = [date.fromisoformat(f.stem[5:]) for f in cache.glob("data_*.json")]
    # the two newest windows are always refetched: settled spreads for D−3..D−1 and the newest day itself
    for frm in gap_windows(starts, last - timedelta(days=6)) + [last - timedelta(days=5), last - timedelta(days=2)]:
        rd = client.get_round_data(delivery_from=frm, delivery_to=frm + timedelta(days=3))
        (cache / f"data_{frm}.json").write_text(json.dumps(rd, default=str))
    return str(last)


def main() -> None:
    sys.path.insert(0, str(ROOT / "kit"))
    from sf_hackathon_client import GameClient

    url = os.environ.get("SF_HACKATHON_API_URL", "https://hackathon.ana.secfo.dev")
    with GameClient(url, os.environ["SF_HACKATHON_API_KEY"], timeout=10.0, max_retries=2) as c:
        print("newest curve day", refresh(c), flush=True)
    tab = table([Path(p) for p in sys.argv[1:]] + [LIVE / "v2rb_shat.jsonl"])
    out = CACHE.parent / "out" / "crowd_table.pkl"
    tab.to_pickle(out)
    print(out, tab.shape, tab.d.min(), tab.d.max(), "days with s_hat", tab.dropna(subset=["s_hat"]).d.nunique())


if __name__ == "__main__":
    main()
