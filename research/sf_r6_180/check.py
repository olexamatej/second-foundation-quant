"""sf_r6_180 check kit: read-only measurements on settled days of one cap phase (built for the first 180 MW days).

Usage (from the repo root):
  .venv/bin/python -I research/sf_r6_180/shat_from_log.py && .venv/bin/python -I research/sf_r6_180/check.py --from <first 180 day> --to <last settled> --cap 180 --book-cap 180 --fetch --rd-dir /tmp/sfrefit_nh --shat research/sf_r6_180/out/shat_log.parquet
  # dry run on 60 MW (reproduces research/sf_r5_nh):
  .venv/bin/python -I research/sf_r6_180/check.py --from 2025-07-31 --to 2026-04-25 --cap 60 \
      --shat research/sf_r5_nh/out/shat_full.parquet --h13-from 2026-01-26 --rd-dir /tmp/sfrefit_nh

--fetch does GETs only (curves, round data), 0.25 s apart, and skips files on disk. The key is read as in
research/sf60_lead/fetch_curves.py and is never printed. Nothing here writes orders or touches sf-* services.

Steps (all per hour, delivery hours 06-23 UTC, the hours the live book trades):
 1. data: released curve (data/orders_decode/curves), DA + realised + realised fundamentals (round data), our logged
    book (runs/live/pnl.jsonl, /tmp/sfm/pnl.jsonl), team day PnL (failover api/teams/day, optional).
 2. crowd: decode.extract_day (same as sf_r4_cr/build.py, sf_r5_nh/build_net.py): net = all decoded team MW, crowd = net − ours.
 3. traded Ŝ: --shat parquet (s_final) if given, else inverted from the logged book: anchor A of the passive half
    (sf_r5_nh/prep.anchor) minus the logged D̂ (runs/live/v2rd_dhat.jsonl) minus the v2rd bias (bot.strategy_v2rd.bias).
 4. K: (br) residual of spread on the 2023-24 fundamentals-imbalance mapping ~ net; (cr) spread ~ Ŝ + net (+ day FE).
 5. edge by |Ŝ| bucket and by crowd-agreement quartile; our actual logged PnL by the same cuts.
 6. re-clear the pre-registered variants against live H13 on the base curves (bot._v2_backtest.clear_book), at K_self
    0.0087 / 0.02 / 0.028 (realised' = realised − K_self·(net_alt − net_actual)).
"""
from __future__ import annotations

import argparse
import warnings
import glob
import json
import os
import sys
import time
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
warnings.filterwarnings("ignore")
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "research/orders_decode"))
sys.path.insert(0, str(ROOT / "research/sf_r6_180"))  # prep.py vendored from sf_r5_nh (archived in 1a93120)
import decode  # noqa: E402
from bot import strategy_v2rs as rs  # noqa: E402
from bot import strategy_v2rd as v2rd  # noqa: E402
from bot._v2_backtest import clear_book  # noqa: E402
from bot.impact import clear  # noqa: E402
from prep import anchor, strip  # noqa: E402  (sf_r5_nh/prep.py; import has no side effects)

CURVES = ROOT / "data/orders_decode/curves"
LO, HI = -500.0, 4000.0
KS = (0.0087, 0.02, 0.028)
OUT = Path(__file__).resolve().parent / "out"
URL = "https://hackathon.ana.secfo.dev"
FAILOVER = "https://sf.krejzac.cz/api/teams/day?day="


# ---------------------------------------------------------------- data
def days_between(a: str, b: str) -> list[str]:
    d0, d1 = date.fromisoformat(a), date.fromisoformat(b)
    return [str(d0 + timedelta(days=i)) for i in range((d1 - d0).days + 1)]


def fetch(days: list[str], rd_dir: Path) -> None:
    """GET-only: curves for days (and day−1, needed for lag features) and round data in 3-day chunks."""
    sys.path.insert(0, str(ROOT / "kit"))
    from sf_hackathon_client import GameClient
    key = os.environ.get("SF_HACKATHON_API_KEY") or Path.home().joinpath(".config/sf-hackathon/api_key").read_text().strip()
    rd_dir.mkdir(parents=True, exist_ok=True)
    want = sorted(set(days) | {str(date.fromisoformat(days[0]) - timedelta(days=i)) for i in range(1, 9)})
    with GameClient(URL, key, timeout=60.0, max_retries=3) as c:
        for d in want:
            p = CURVES / f"curves_{d}.json"
            if not p.exists():
                dd = date.fromisoformat(d)
                cv = c.get_day_ahead_curves(delivery_from=dd, delivery_to=dd + timedelta(days=1))
                if (cv.get("days") or [{}])[0].get("available") and cv.get("products"):
                    p.write_text(json.dumps(cv, default=str))
                    print("curve ok", d, flush=True)
                else:
                    print("curve not available", d, flush=True)
                time.sleep(0.25)
        d = date.fromisoformat(want[0])
        while d <= date.fromisoformat(days[-1]):
            p = rd_dir / f"rd_{d}.json"
            if not p.exists() or d + timedelta(days=3) > date.fromisoformat(days[-1]) - timedelta(days=1):
                r = c.get_round_data(delivery_from=d, delivery_to=d + timedelta(days=3))
                p.write_text(json.dumps(r, default=str))
                time.sleep(0.25)
            d += timedelta(days=3)


def round_data(rd_dirs: list[Path]) -> pd.DataFrame:
    """Hourly frame: outlook + realised fundamentals + market (later files win)."""
    O, R, M = {}, {}, {}
    for f in sorted(p for d in rd_dirs for p in d.glob("rd_*.json")):
        r = json.load(open(f))
        for o in r.get("outlook", []):
            O[o["delivery_start"] if "delivery_start" in o else o["delivery_utc"]] = o
        for o in r.get("realised_fundamentals", []):
            if o.get("realised_available"):
                R[o["delivery_start"]] = o
        for o in r.get("market", []):
            if o.get("realised_available") and o.get("settlement_price_eur_mwh") is not None:
                M[o["delivery_start"]] = o

    def df(d):
        x = pd.DataFrame(list(d.values()))
        key = "delivery_start" if "delivery_start" in x else "delivery_utc"
        x.index = pd.to_datetime(x[key], utc=True)
        return x.drop(columns=[c for c in ["delivery_start", "delivery_end", "delivery_utc", "realised_available"] if c in x])
    fr = df(O).join(df(R), how="left", rsuffix="_r").join(df(M), how="left", rsuffix="_m")
    fr = fr.rename(columns={"settlement_price_eur_mwh": "realised_price_eur_mwh"})
    fr = fr[~fr.index.duplicated(keep="last")].sort_index()
    fr["spread"] = fr.realised_price_eur_mwh - fr.day_ahead_price_eur_mwh
    return fr


def logs() -> dict:
    by = {}
    for f in ["/tmp/sfm/pnl.jsonl", str(ROOT / "runs/live/pnl.jsonl")]:
        if Path(f).exists():
            for line in open(f):
                r = json.loads(line)
                by[r["round"]] = r
    return by


def team_days(days: list[str], cache: Path) -> pd.DataFrame:
    """Per-team day PnL from the read-only failover (public, no key). Optional: empty frame if unreachable."""
    import urllib.request
    cache.mkdir(parents=True, exist_ok=True)
    rows = []
    for d in days:
        p = cache / f"td_{d}.json"
        if not p.exists():
            try:
                req = urllib.request.Request(FAILOVER + d, headers={"User-Agent": "curl/8.5.0", "Accept": "application/json"})
                with urllib.request.urlopen(req, timeout=20) as r:
                    j = json.loads(r.read())
                if j.get("complete"):
                    p.write_text(json.dumps(j))
                time.sleep(0.25)
            except Exception as e:  # failover down: report without team table
                print("teams/day unavailable", d, type(e).__name__, getattr(e, "code", ""))
                continue
        if not p.exists():
            continue
        j = json.loads(p.read_text())
        for t in j.get("teams", []):
            rows.append(dict(day=d, team=t["team_name"], us=t.get("is_us", False), pnl=t["pnl_eur"],
                             cap=j.get("cap_mw"), full_buy=j["benchmarks"]["full_buy_eur"]))
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- crowd decode (sf_r4_cr/build.py logic per day)
def decode_day(prods: list[dict], cap: float, ours: np.ndarray) -> pd.DataFrame:
    orders, _ = decode.extract_day(prods, cap)
    h = orders.assign(s=np.where(orders.side == "buy", 1, -1) * orders.fill_mw)
    amb = h[h.kind == "ambig"].groupby("hour").fill_mw.sum().reindex(range(24), fill_value=0.0)
    h = h[h.kind != "ambig"]
    net = h.groupby("hour").s.sum().reindex(range(24), fill_value=0.0)
    return pd.DataFrame({"hour": range(24), "net": net.to_numpy(), "ambig": amb.to_numpy(), "ours": ours,
                         "crowd": net.to_numpy() - ours})


# ---------------------------------------------------------------- traded Ŝ inversion from the logged book
def dhat_log() -> dict:
    d = {}
    p = ROOT / "runs/live/v2rd_dhat.jsonl"
    for line in open(p):
        try:
            r = json.loads(line)
            d[pd.Timestamp(r["delivery_utc"]).tz_convert("UTC")] = float(r["d_hat"])
        except Exception:
            continue
    return d


def invert_s(day: str, byh: dict, fr: pd.DataFrame, dh: dict) -> dict:
    """Ŝ_traded per hour = sgn·(A − D̂ − b); b = v2rd.bias at the gate (0 if v2rd would not apply it)."""
    gate = pd.Timestamp(day, tz="UTC") - pd.Timedelta(hours=12)
    sp = fr[["day_ahead_price_eur_mwh"]].rename(columns={"day_ahead_price_eur_mwh": "da"}).dropna()
    sp = sp[(sp.index >= gate - pd.Timedelta(days=8)) & (sp.index < gate)].reset_index(names="delivery_utc")
    b, n = v2rd.bias(sp, gate, dh)
    if n < v2rd.MIN_HOURS or not np.isfinite(b) or abs(b) > v2rd.MAX_ABS_BIAS:
        b = 0.0
    out = {}
    for hr, rows in byh.items():
        t = pd.Timestamp(day, tz="UTC") + pd.Timedelta(hours=hr)
        orders = [(h["side"], float(h["price"]), float(h["mw"])) for h in rows]
        if len(orders) < 2 or t not in dh:
            continue
        sg = 1.0 if orders[0][0] == "buy" else -1.0
        out[hr] = sg * max(sg * (anchor(orders) - dh[t] - b), 1e-6)
    return out


# ---------------------------------------------------------------- stats helpers
def ols(y, Xs):
    X = np.column_stack([np.ones(len(y))] + list(Xs))
    b, *_ = np.linalg.lstsq(X, y, rcond=None)
    r = y - X @ b
    cov = np.linalg.pinv(X.T @ X) * (r @ r) / max(1, len(y) - X.shape[1])
    return b, b / np.sqrt(np.maximum(np.diag(cov), 1e-30))


def day_stats(x: pd.Series) -> dict:
    d = x.groupby(x.index.floor("D")).sum()
    t = d.mean() / d.std(ddof=1) * np.sqrt(len(d)) if len(d) > 1 and d.std() > 0 else np.nan
    ex5 = d.drop(d.nlargest(5).index).sum() if len(d) > 5 else np.nan
    return dict(n=len(d), mean=d.mean(), t=t, ex5=ex5, pos=int((d > 0).sum()), neg=int((d < 0).sum()))


def fmt(s: dict) -> str:
    ex = "n/a" if not np.isfinite(s["ex5"]) else f"{s['ex5']/1e3:+.0f}k"
    return f"{s['mean']:+7.0f}/d t {s['t']:+5.2f} ex5 {ex} d+{s['pos']}/−{s['neg']}"


HIST_COEF = None


def hist_mapping() -> np.ndarray:
    """2023-24 OLS spread ~ 1 + e_solar + e_wind + e_load + e_th (sf_r4_br/teams.py). Cached in out/."""
    p = OUT / "hist_mapping.npy"
    if p.exists():
        return np.load(p)
    from bot import _v2_core as core
    from bot.features import da_blend
    h = core.history_frame()
    if "solar_da" not in h:
        h = h.join(da_blend(h))
    h = h.loc["2023-01-01":"2024-12-31"]
    E = efeat(h)
    ok = E.notna().all(axis=1) & h.spread_eur_mwh.notna()
    c, *_ = np.linalg.lstsq(np.column_stack([np.ones(ok.sum()), E[ok].to_numpy()]), h.spread_eur_mwh[ok].to_numpy(), rcond=None)
    OUT.mkdir(exist_ok=True)
    np.save(p, c)
    return c


def efeat(f: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame({"e_solar": (f.solar_mw - f.solar_da) / 1e3, "e_wind": (f.wind_mw - f.wind_da) / 1e3,
                         "e_load": (f.demand_mw - f.load_da) / 1e3,
                         "e_th": (f.thermal_available_mw - f.thermal_announced_mw) / 1e3}, index=f.index)


# ---------------------------------------------------------------- main
def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="a", required=True)
    ap.add_argument("--to", dest="b", required=True)
    ap.add_argument("--cap", type=float, required=True, help="phase cap MW (books must match it)")
    ap.add_argument("--book-cap", type=float, default=None,
                    help="our per-product MW limit (live QMAX_MW, e.g. 60 under the 180 MW game cap); default = --cap")
    ap.add_argument("--fetch", action="store_true")
    ap.add_argument("--shat", default=None, help="parquet with delivery_utc, s_final (else invert from the logged book)")
    ap.add_argument("--h13-from", default="0000", help="days before this were traded without H13 (dry run: 2026-01-26)")
    ap.add_argument("--rd-dir", action="append", default=None)
    ap.add_argument("--no-teams", action="store_true")
    a = ap.parse_args()
    bc = a.book_cap if a.book_cap is not None else a.cap
    days = days_between(a.a, a.b)
    rd_dirs = [Path(x) for x in (a.rd_dir or ["/tmp/k180/rd"])]
    if a.fetch:
        fetch(days, rd_dirs[0])
    fr = round_data(rd_dirs)
    from bot.features import da_blend
    try:
        if "solar_da" not in fr:
            fr = fr.join(da_blend(fr))
    except Exception as e:
        print("da_blend failed (br K skipped):", type(e).__name__, e)
    L = logs()
    dh = dhat_log() if a.shat is None else {}
    sh = pd.read_parquet(a.shat).set_index("delivery_utc").s_final if a.shat else None

    # ---- per-hour assembly
    recs, crowd_rows, inv_chk = [], [], []
    alldays = [str(date.fromisoformat(days[0]) - timedelta(days=1))] + days
    for day in alldays:
        cp = CURVES / f"curves_{day}.json"
        if not cp.exists():
            continue
        c = json.load(open(cp))
        lg = L.get(c["days"][0]["source_round_id"])
        ours = np.zeros(24)
        byh = {}
        if lg:
            for h in lg.get("hours") or []:
                byh.setdefault(int(h["hour"]), []).append(h)
                ours[int(h["hour"])] += float(h.get("filled") or 0) * (1 if h["side"] == "buy" else -1)
        cd = decode_day(c["products"], a.cap, ours).assign(day=day, has_log=bool(lg))
        crowd_rows.append(cd)
        if day not in days or not lg:
            continue
        mw_cap = max((sum(float(x["mw"]) for x in v) for v in byh.values()), default=0.0)
        if mw_cap > bc + 1e-6 or (bc > 60 and mw_cap <= 60 + 1e-6):
            print(f"WARN {day}: logged book max {mw_cap:.1f} MW/hour does not fit book cap {bc}")
        s_inv = invert_s(day, byh, fr, dh) if sh is None else {}
        weak = 13.0 if day >= a.h13_from else 0.0
        for pr in c["products"]:
            t = pd.Timestamp(pr["delivery_start"]).tz_convert("UTC")
            hr = t.hour
            rows = byh.get(hr, [])
            if hr < 6 or t not in fr.index or not np.isfinite(fr.realised_price_eur_mwh.get(t, np.nan)):
                continue
            orders = [(h["side"], float(h["price"]), float(h["mw"])) for h in rows]
            s = float(sh.get(t, np.nan)) if sh is not None else s_inv.get(hr, np.nan)
            if len(orders) != 10 or not np.isfinite(s) or s == 0:
                continue
            p = np.asarray(pr["price_eur_mwh"], float)
            Sb, Db = strip(p, np.asarray(pr["cumulative_supply_mw"], float), np.asarray(pr["cumulative_demand_mw"], float), orders)
            sg = 1.0 if orders[0][0] == "buy" else -1.0
            d = anchor(orders) - sg * abs(s)
            rs.WEAK_S = weak
            rb = rs.ladder(s, d, bc, 10, LO, HI)
            exact = (np.sign(s) == sg and len(rb) == 10
                     and max(abs(x[1] - y[1]) for x, y in zip(sorted(rb), sorted(orders))) < 0.02
                     and abs(sum(o[2] for o in rb) - sum(o[2] for o in orders)) < 0.05)
            net_act = float(sum((h["filled"] if h["side"] == "buy" else -h["filled"]) for h in rows))
            pnl_log = float(sum(h.get("pnl") or 0 for h in rows))
            recs.append(dict(t=t, day=day, hour=hr, p=p, S=Sb, D=Db, d=d, s=s, weak=weak, exact=exact,
                             real=float(fr.realised_price_eur_mwh[t]), net_act=net_act, pnl_log=pnl_log))
    rs.WEAK_S = 13.0
    if not recs:
        print("no hours with a full logged book + realised price + curve in the window")
        return
    cr = pd.concat(crowd_rows, ignore_index=True)
    cr.index = pd.to_datetime(cr.day).dt.tz_localize("UTC") + pd.to_timedelta(cr.hour, "h")
    H = pd.DataFrame([{k: v for k, v in r.items() if k not in ("p", "S", "D")} for r in recs]).set_index("t")
    H["spread"] = fr.spread.reindex(H.index).to_numpy()
    H["net"] = cr.net.reindex(H.index).to_numpy()
    H["crowd"] = cr.crowd.reindex(H.index).to_numpy()
    H["ambig"] = cr.ambig.reindex(H.index).to_numpy()
    print(f"=== window {a.a}..{a.b} cap {a.cap:g} MW (book {bc:g}): {len(H)} hours, {H.day.nunique()} days "
          f"(of {len(days)} requested); rebuild-exact share {H.exact.mean():.3f}; Ŝ source: {'parquet' if sh is not None else 'inverted from book'}")

    # ---- 1. crowd size and its response to Ŝ
    print("\n[1] crowd (decoded team net, all teams incl. us; hours 06-23)")
    dm = H.groupby("day")[["net", "s", "crowd"]].mean()
    b, t = ols(H.net.to_numpy(), [H.s.to_numpy()])
    print(f"  sd net hour {H.net.std():.0f} MW | sd day-mean net {dm.net.std():.0f} | mean net {H.net.mean():+.0f} | mean |net| {H.net.abs().mean():.0f}"
          f" | ambig mean {H.ambig.mean():.0f} MW/h")
    print(f"  net ~ Ŝ: {b[1]:.1f} MW per € (t {t[1]:.1f}), corr {np.corrcoef(H.net, H.s)[0,1]:.2f}; "
          f"crowd agrees with sign(Ŝ) {(np.sign(H.crowd) == np.sign(H.s)).mean():.2f}")
    slope = b[1]
    gc = H.groupby("day")[["crowd", "s"]].apply(lambda g: ols(g.crowd.to_numpy(), [g.s.to_numpy()])[0][1] if len(g) > 3 else np.nan).dropna()
    se = gc.std(ddof=1) / np.sqrt(len(gc)) if len(gc) > 1 else np.nan
    print(f"  crowd ~ Ŝ (excl. us), per-day slopes: mean {gc.mean():.1f} MW/€ ± {se:.1f} SE (n {len(gc)} days) | 60 MW ref 16–19; ≥28 = crowding ×2")

    # ---- 2. K two ways
    print("\n[2] K (€/MWh per MW of team net; tax share = K·slope)")
    try:
        c = hist_mapping()
        E = efeat(fr.reindex(H.index))
        ok = E.notna().all(axis=1).to_numpy() & H.spread.notna().to_numpy()
        res = H.spread.to_numpy() - np.column_stack([np.ones(len(H)), E.to_numpy()]) @ c
        bb, tt = ols(res[ok], [H.net.to_numpy()[ok]])
        g = pd.DataFrame({"res": res, "net": H.net, "day": H.day})[ok].groupby("day").mean()
        bd, td = ols(g.res.to_numpy(), [g.net.to_numpy()])
        print(f"  br (fundamentals residual ~ net): hour K {-bb[1]:+.4f} (t {-tt[1]:.1f}, n {ok.sum()}) | day K {-bd[1]:+.4f} (t {-td[1]:.1f}, n {len(g)})"
              f" | tax share {-bb[1]*slope:.2f}")
    except Exception as e:
        print("  br K skipped:", type(e).__name__, e)
    y = H.spread.to_numpy()
    b1, t1 = ols(y, [H.s.to_numpy(), H.net.to_numpy()])
    dmn = lambda col: (H[col] - H.groupby("day")[col].transform("mean")).to_numpy()  # noqa: E731
    b2, t2 = ols(dmn("spread"), [dmn("s"), dmn("net")])
    g = H.groupby("day")[["spread", "s", "net"]].mean()
    b3, t3 = ols(g.spread.to_numpy(), [g.s.to_numpy(), g.net.to_numpy()]) if len(g) > 3 else (np.full(3, np.nan),) * 2
    print(f"  cr (spread ~ Ŝ + net): pooled hour K {-b1[2]:+.4f} (t {-t1[2]:.1f}), b_Ŝ {b1[1]:+.2f} | day-FE hour K {-b2[2]:+.4f} (t {-t2[2]:.1f})"
          f" | day level K {-b3[2]:+.4f} (t {-t3[2]:.1f}, n {len(g)})")
    bn, tn = ols(y - H.s.to_numpy(), [H.net.to_numpy()])
    print(f"  naive (spread − Ŝ) ~ net, no Ŝ control (cr's spurious row): K {-bn[1]:+.4f} (t {-tn[1]:.1f})")
    print(f"  corr(Ŝ, spread) {np.corrcoef(H.s, H.spread)[0,1]:+.3f} | corr(Ŝ, spread + 0.029·net) {np.corrcoef(H.s, H.spread + 0.029*H.net)[0,1]:+.3f}")

    # ---- 3. edge by |Ŝ| bucket and crowd agreement quartile
    print("\n[3] edge: sign(Ŝ)·spread €/MWh (and our logged PnL €/day share) by cut")
    H["edge"] = np.sign(H.s) * H.spread
    H["absb"] = pd.cut(H.s.abs(), [0, 5, 10, 13, 25, 1e9], right=False, labels=["<5", "5-10", "10-13", "13-25", "25+"])
    H["agree"] = H.crowd * np.sign(H.s)
    H["aq"] = pd.qcut(H.agree.rank(method="first"), 4, labels=["Q1 against", "Q2", "Q3", "Q4 with"])
    nd = H.day.nunique()
    for col in ["absb", "aq"]:
        tb = H.groupby(col, observed=True).agg(n=("edge", "size"), edge=("edge", "mean"), agree_mw=("agree", "mean"),
                                               pnl_day=("pnl_log", lambda x: x.sum() / nd))
        print(tb.round(2).to_string())
    xt = H.groupby(["absb", "aq"], observed=True).edge.mean().unstack().round(2)
    print("  edge |Ŝ| bucket × agreement quartile:\n" + xt.to_string())
    print(f"  our logged PnL {H.pnl_log.sum()/nd:+.0f} €/day over {nd} days (hours 06-23 with a full book)")

    # ---- 4. re-clear variants
    print("\n[4] re-clear vs live H13 (paired daily Δ, all three K_self)")
    recs_ = [r for r in recs]
    net = cr.net
    day_idx = H.index.floor("D")
    H["net_l1"] = net.reindex(H.index - pd.Timedelta(days=1)).to_numpy()
    dmean = net[net.index.hour >= 0].groupby(net.index.floor("D")).mean()
    H["net_dm1"] = (day_idx - pd.Timedelta(days=1)).map(dmean).to_numpy()
    sp = fr.spread.dropna()
    y12 = sp[sp.index.hour < 12].groupby(sp[sp.index.hour < 12].index.floor("D")).mean()
    H["ry12"] = (day_idx - pd.Timedelta(days=1)).map(y12).to_numpy()
    H["nh"] = net_hat_wf(H, bc)

    def run(s_vec, cap=bc, weak_override=None):
        out = np.zeros((len(recs_), len(KS)))
        for j, (r, s) in enumerate(zip(recs_, s_vec)):
            if not np.isfinite(s) or s == 0:
                continue
            rs.WEAK_S = r["weak"] if weak_override is None else weak_override
            bk = rs.ladder(float(s), r["d"], cap, 10, LO, HI)
            if not bk:
                continue
            _, pb, fb = clear_book(r["p"], r["S"], r["D"], bk)
            n = float(sum(f if o[0] == "buy" else -f for o, f in zip(bk, fb)))
            for i, k in enumerate(KS):
                out[j, i] = n * (r["real"] - k * (n - r["net_act"]) - pb)
        rs.WEAK_S = 13.0
        return pd.DataFrame(out, index=H.index, columns=[f"K{k}" for k in KS])

    s = H.s.to_numpy()
    base = run(s)
    bl = {c: base[c].groupby(base.index.floor("D")).sum().mean() for c in base}
    print("  baseline H13 re-cleared: " + " | ".join(f"{c} {v:+.0f}/d" for c, v in bl.items())
          + f" | logged {H.pnl_log.groupby(H.day).sum().mean():+.0f}/d")
    small = lambda T: np.where(np.abs(s) < T, -s, s)  # noqa: E731
    V = {
        "flip |Ŝ|<6": small(6), "flip |Ŝ|<13": small(13), "cut |Ŝ|<13": np.where(np.abs(s) < 13, 0.0, s),
        "half size (cap/2)": ("cap", s, bc / 2),
        "Ŝ − 0.029·net_hat": s - 0.029 * H.nh.to_numpy(),
        "Ŝ − 0.0145·net_hat": s - 0.0145 * H.nh.to_numpy(),
        "no H13 (WEAK_S 0)": ("weak", s, 0.0),
    }
    for name, v in V.items():
        if isinstance(v, tuple) and v[0] == "cap":
            alt = run(v[1], cap=v[2])
        elif isinstance(v, tuple) and v[0] == "weak":
            alt = run(v[1], weak_override=v[2])
        else:
            alt = run(v)
        dd = alt - base
        fl = (np.sign(v if not isinstance(v, tuple) else v[1]) != np.sign(s)).mean()
        print(f"  {name:22s} flips {fl:.2f} || " + " | ".join(f"K{k}: " + fmt(day_stats(dd[f'K{k}'])) for k in KS))

    # ---- 5. team results
    if not args_no_teams(a):
        td = team_days(sorted(H.day.unique()), Path("/tmp/k180/teams"))
        if len(td):
            caps = sorted(td.cap.dropna().unique())
            t = td.groupby("team").agg(mean=("pnl", "mean"), sd=("pnl", "std"), n=("pnl", "size"), us=("us", "max"))
            t["t"] = t["mean"] / t["sd"] * np.sqrt(t["n"])
            print(f"\n[5] team day PnL (failover api/teams/day; caps seen {caps}); full_buy mean {td.groupby('day').full_buy.first().mean():+.0f}/d")
            print(t.sort_values("mean", ascending=False).head(8).round(1).to_string())
            us = t[t.us]
            if len(us):
                print(f"  us: rank {int((t['mean'] > us['mean'].iloc[0]).sum()) + 1} of {len(t)}")


def args_no_teams(a) -> bool:
    return a.no_teams


def net_hat_wf(H: pd.DataFrame, cap: float) -> np.ndarray:
    """Walk-forward net_hat: ridge(net ~ 1, Ŝ, net(D−1,h), daymean net(D−1), ry12) fitted on days < D in the window
    (≥ 3 days), else the 60 MW Ŝ-only fit (sf_r5_nh F3: −111.7 + 18.0·Ŝ) scaled by cap/60."""
    cols = ["s", "net_l1", "net_dm1", "ry12"]
    out = np.full(len(H), np.nan)
    days = sorted(H.day.unique())
    for i, d in enumerate(days):
        m = (H.day == d).to_numpy()
        tr = H[H.day.isin(days[:i])].dropna(subset=cols + ["net"])
        g = H[m]
        if tr.day.nunique() >= 3 and g[cols].notna().all(axis=1).all():
            X = np.column_stack([np.ones(len(tr))] + [tr[c].to_numpy(float) for c in cols])
            b = np.linalg.solve(X.T @ X + np.diag(np.r_[0, np.ones(len(cols))]), X.T @ tr.net.to_numpy())
            out[m] = np.column_stack([np.ones(len(g))] + [g[c].to_numpy(float) for c in cols]) @ b
        else:
            out[m] = (cap / 60.0) * (-111.7 + 18.0 * g.s.to_numpy())
    return out


if __name__ == "__main__":
    main()
