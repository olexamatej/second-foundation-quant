"""Hourly net flow of the OTHER teams from released live DA curves: hour × day × side, market vs limit.

Read-only, no API calls. Inputs:
  curves  research/scripts/live_impact/cache/curves_*.json (+ data_*.json for the load blend of the 1200-cap estimate)
  ours    research/crowd_hours/cache/pnl.jsonl (copy of VM runs/live/pnl.jsonl; our hourly side and fill)

Per delivery hour (UTC):
  buy_mkt   team buys at the 1200 cap (= D(1200) − load blend − zero-team bias; sd ≈ 40–50 MW noise)
  sell_mkt  filled team sells priced ≤ −489 (the −500 floor = market sell)
  buy_lim / sell_lim   filled team limit orders (teams.py rules; thermal artefacts > 20 MW above −89.85 removed)
            minus OUR own fill (our orders are limits)
  others    = buy_mkt + buy_lim − sell_mkt − sell_lim  (+ = net buy)

Gate-legal forecast of others(D, h) uses only days ≤ D − lag (lag 2 default: D−1 curves are not out at the gate).
Predictors: zero | lvl (EWMA of the daily mean) | hm (expanding hour mean) | ew (EWMA hour mean, half-life hl days).

  uv run python -I research/crowd_hours/flow.py                 # last 14 days profile + forecast for the next day
  uv run python -I research/crowd_hours/flow.py --days 30 --lag 1
  uv run python -I research/crowd_hours/flow.py --report         # stability + OOS R² table (out/flow_report.md)
  uv run python -I research/crowd_hours/flow.py --self-check     # PASS/FAIL against known truth
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
LI = ROOT / "research/scripts/live_impact"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(LI))

PNL = HERE / "cache/pnl.jsonl"
OUT = HERE / "out"
FLOOR_CUT = -489.0
HL = 7.0


# ---------------------------------------------------------------- pure functions
def split_flows(prod: dict, orders: pd.DataFrame, own_signed: float) -> dict:
    """One product: market vs limit filled team flow at the curve's clearing price (ties 50 %)."""
    from bot.impact import clear
    P, _ = clear(np.asarray(prod["price_eur_mwh"], float), np.asarray(prod["cumulative_supply_mw"], float),
                 np.asarray(prod["cumulative_demand_mw"], float))
    o = orders
    b, s = o[o.side == "buy"], o[o.side == "sell"]

    def filled(x: pd.DataFrame, buy: bool) -> float:
        inside = x.price > P + 1e-9 if buy else x.price < P - 1e-9
        return float(x.mw[inside].sum() + 0.5 * x.mw[np.isclose(x.price, P)].sum())

    sm = s[s.price <= FLOOR_CUT]
    sl = s[s.price > FLOOR_CUT]
    r = dict(da_curve=P, buy_mkt=float(o[o.side == "buy_cap_est"].mw.sum()), sell_mkt=filled(sm, False),
             buy_lim=filled(b, True), sell_lim=filled(sl, False), own=own_signed)
    r["buy_lim"] -= max(own_signed, 0.0)
    r["sell_lim"] -= max(-own_signed, 0.0)
    r["others_mkt"] = r["buy_mkt"] - r["sell_mkt"]
    r["others_lim"] = r["buy_lim"] - r["sell_lim"]
    r["others"] = r["others_mkt"] + r["others_lim"]
    return r


def ewm_prior(P: pd.DataFrame, lag: int, hl: float) -> pd.DataFrame:
    """Row D = EWMA (half-life hl days) of rows ≤ D − lag; NaN until 3 days are known."""
    e = P.ewm(halflife=hl, min_periods=3).mean()
    return e.shift(lag)


def forecasts(P: pd.DataFrame, lag: int = 2, hl: float = HL) -> dict[str, pd.DataFrame]:
    """Gate-legal forecasts of the day × hour panel P (rows sorted by day)."""
    lvl = P.mean(axis=1).ewm(halflife=hl, min_periods=3).mean().shift(lag)
    hm = P.expanding(min_periods=3).mean().shift(lag)
    return {"zero": P * 0.0, "lvl": pd.DataFrame(np.repeat(lvl.values[:, None], P.shape[1], 1), P.index, P.columns),
            "hm": hm, "ew": ewm_prior(P, lag, hl)}


def oos_r2(P: pd.DataFrame, F: pd.DataFrame, bench: pd.DataFrame) -> float:
    m = P.notna() & F.notna() & bench.notna()
    e1 = ((P - F)[m] ** 2).sum().sum()
    e0 = ((P - bench)[m] ** 2).sum().sum()
    return float(1 - e1 / e0)


def stability(P: pd.DataFrame) -> dict:
    h1, h2 = P.iloc[: len(P) // 2].mean(), P.iloc[len(P) // 2:].mean()
    tot = P.stack().var()
    return dict(corr_half=float(h1.corr(h2)), corr_oddeven=float(P.iloc[1::2].mean().corr(P.iloc[::2].mean())),
                share_hour=float(P.mean().var() / tot), share_day=float(P.mean(axis=1).var() / tot))


# ---------------------------------------------------------------- I/O
def own_hours(path: Path = PNL) -> pd.DataFrame:
    """Our signed fill, order MW and side per delivery hour (last non-voided round of a day)."""
    by: dict = {}
    for line in path.read_text().splitlines():
        r = json.loads(line)
        if not r.get("voided_by"):
            by[r["day"]] = r if r["day"] not in by or r.get("submitted_utc", "") >= by[r["day"]].get("submitted_utc", "") else by[r["day"]]
    rows = []
    for day, r in by.items():
        for h in r["hours"]:
            sg = 1.0 if h["side"] == "buy" else -1.0
            rows.append(dict(t=pd.Timestamp(f"{day}T{h['hour']}:00", tz="UTC"), side=sg if h.get("mw") else 0.0,
                             own=sg * float(h.get("filled") or 0.0), own_mw=float(h.get("mw") or 0.0),
                             own_px=h.get("price"), da=h.get("da"), realised=h.get("realised")))
    return pd.DataFrame(rows).set_index("t").sort_index()


def build(pnl: Path = PNL, cache: Path = LI / "cache") -> pd.DataFrame:
    from analyze import cap_bias, live_frame, view
    from teams import team_orders
    df = live_frame()
    df.index = pd.to_datetime(df.index, utc=True)
    load = view(df)["load"]
    cb = cap_bias()
    own = own_hours(pnl)
    rows = []
    for f in sorted(cache.glob("curves_*.json")):
        prods = json.loads(f.read_text())["products"]
        if not prods:
            continue
        lb = {p["delivery_start"]: float(load.get(pd.Timestamp(p["delivery_start"]), np.nan)) for p in prods}
        o = team_orders(prods, {k: (0.0 if np.isnan(v) else v) for k, v in lb.items()}, cb)
        o = o[~(o.side.isin(["buy", "sell"]) & (o.mw > 20.001) & (o.price > -89.85))]  # thermal artefacts
        for p in prods:
            t = pd.Timestamp(p["delivery_start"])
            ow = float(own.own.get(t, 0.0)) if t in own.index else 0.0
            r = split_flows(p, o[o.delivery_start == p["delivery_start"]], ow)
            if np.isnan(lb[p["delivery_start"]]):
                r["buy_mkt"] = r["others_mkt"] = r["others"] = np.nan
            r.update(t=t, side=float(own.side.get(t, 0.0)) if t in own.index else np.nan,
                     da_log=own.da.get(t, np.nan) if t in own.index else np.nan,
                     realised=own.realised.get(t, np.nan) if t in own.index else np.nan)
            rows.append(r)
    tf = pd.DataFrame(rows).set_index("t").sort_index()
    tf["day"] = tf.index.strftime("%Y-%m-%d")
    tf["hour"] = tf.index.hour
    return tf


def panel(tf: pd.DataFrame, col: str) -> pd.DataFrame:
    return tf.pivot_table(index="day", columns="hour", values=col).sort_index()


def load_tf(refresh: bool = False) -> pd.DataFrame:
    p = HERE / "cache/tf_hours.parquet"
    if p.exists() and not refresh and p.stat().st_mtime > max(f.stat().st_mtime for f in (LI / "cache").glob("curves_*.json")):
        return pd.read_parquet(p)
    tf = build()
    tf.to_parquet(p)
    return tf


# ---------------------------------------------------------------- reports
def report(tf: pd.DataFrame) -> str:
    L = [f"days {tf.day.min()}..{tf.day.max()} ({tf.day.nunique()}), all at 20 MW (no curves after 05-15 in cache)"]
    L.append("\n| series | mean | sd | corr 1./2. half | corr odd/even | var: hour / day | OOS R² vs 0: lvl / hm / ew | OOS R² vs lvl: hm / ew |")
    L.append("|---|---|---|---|---|---|---|---|")
    for col in ["others", "others_mkt", "others_lim", "buy_mkt", "sell_mkt", "buy_lim", "sell_lim"]:
        P = panel(tf, col).dropna(how="all")
        st = stability(P)
        for lag in (2, 1):
            F = forecasts(P, lag)
            r0 = [oos_r2(P, F[k], F["zero"]) for k in ("lvl", "hm", "ew")]
            rl = [oos_r2(P, F[k], F["lvl"]) for k in ("hm", "ew")]
            L.append(f"| {col} lag{lag} | {P.stack().mean():+.0f} | {P.stack().std():.0f} | {st['corr_half']:+.2f} | "
                     f"{st['corr_oddeven']:+.2f} | {st['share_hour']:.2f} / {st['share_day']:.2f} | "
                     + " / ".join(f"{x:+.2f}" for x in r0) + " | " + " / ".join(f"{x:+.2f}" for x in rl) + " |")
    for col in ["others", "others_mkt", "others_lim"]:
        P = panel(tf, col)
        M = P.groupby(P.index.str[:7]).mean()
        L.append(f"\n{col} hour profile by month (MW, UTC hours):\n" + M.round(0).astype("Int64").to_string())
    return "\n".join(L)


def show(tf: pd.DataFrame, days: int, lag: int) -> str:
    P = panel(tf, "others")
    Pm, Pl = panel(tf, "others_mkt"), panel(tf, "others_lim")
    last = P.index[-days:]
    F = forecasts(P, lag)
    nxt_ew = P.ewm(halflife=HL, min_periods=3).mean().iloc[-1]
    L = [f"others' net flow (MW, + = buy), last {len(last)} days {last[0]}..{last[-1]}; forecast = EWMA hl {HL:g} d"]
    L.append("hour " + " ".join(f"{h:>5d}" for h in P.columns))
    L.append("mean " + " ".join(f"{v:+5.0f}" for v in P.loc[last].mean()))
    L.append("mkt  " + " ".join(f"{v:+5.0f}" for v in Pm.loc[last].mean()))
    L.append("lim  " + " ".join(f"{v:+5.0f}" for v in Pl.loc[last].mean()))
    L.append("sd   " + " ".join(f"{v:5.0f}" for v in P.loc[last].std()))
    L.append(f"next day (uses days ≤ {P.index[-1]}, i.e. valid for D = last + {lag}):")
    L.append("F̂    " + " ".join(f"{v:+5.0f}" for v in nxt_ew))
    r = oos_r2(P.loc[last], F["ew"].loc[last], F["zero"].loc[last])
    L.append(f"OOS R² (ew vs 0) on these days at lag {lag}: {r:+.2f}")
    side = panel(tf, "side").loc[last]
    same = (np.sign(P.loc[last]) == side) & (side != 0)
    L.append("our side same as crowd (share of hours): " + " ".join(f"{v:5.2f}" for v in same.mean()))
    return "\n".join(L)


# ---------------------------------------------------------------- self-check
def self_check() -> bool:
    ok = True

    def chk(name: str, cond: bool, msg: str) -> None:
        nonlocal ok
        ok &= bool(cond)
        print(f"{'PASS' if cond else 'FAIL'}  {name}: {msg}")

    # 1) synthetic panel with known hour profile + day level + noise: theoretical OOS R² of the true profile
    rng = np.random.default_rng(0)
    nd = 400
    prof = 60 * np.sin(np.arange(24) / 24 * 2 * np.pi)
    lvl = rng.normal(0, 50, nd)
    P = pd.DataFrame(prof[None, :] + lvl[:, None] + rng.normal(0, 40, (nd, 24)),
                     index=[f"d{i:04d}" for i in range(nd)], columns=range(24))
    F = forecasts(P, 2, hl=60)
    true = pd.DataFrame(np.repeat(prof[None, :], nd, 0), P.index, P.columns)
    r_true = oos_r2(P.iloc[50:], true.iloc[50:], F["zero"].iloc[50:])
    r_ew = oos_r2(P.iloc[50:], F["ew"].iloc[50:], F["zero"].iloc[50:])
    th = prof.var() / (prof.var() + 50 ** 2 + 40 ** 2)
    chk("synthetic true-profile R²", abs(r_true - th) < 0.03, f"{r_true:.3f} vs theory {th:.3f}")
    chk("synthetic EWMA recovers profile", r_ew > th - 0.06 and r_ew < th + 0.03, f"{r_ew:.3f} vs {th:.3f}")
    st = stability(P)
    chk("synthetic stability", st["corr_half"] > 0.9, f"corr halves {st['corr_half']:.2f}")
    # gate-legality: forecast for day D must not change when day D (and D−1 at lag 2) is perturbed
    P2 = P.copy()
    P2.iloc[200:202] += 1e4
    F2 = forecasts(P2, 2, hl=60)
    chk("no look-ahead (lag 2)", np.allclose(F["ew"].iloc[:202].fillna(0), F2["ew"].iloc[:202].fillna(0)),
        "rows ≤ D unaffected by days D−1, D")
    # 2) split on a synthetic product: market at the floor/cap, a limit inside, one outside, ties at 50 %
    prod = dict(price_eur_mwh=[-500, 10, 50, 1200], cumulative_supply_mw=[100, 200, 300, 400],
                cumulative_demand_mw=[400, 300, 200, 100])
    from bot.impact import clear
    Pc, _ = clear(np.array(prod["price_eur_mwh"], float), np.array(prod["cumulative_supply_mw"], float),
                  np.array(prod["cumulative_demand_mw"], float))
    o = pd.DataFrame([("t", "sell", -500.0, 15.0), ("t", "sell", Pc - 5, 7.0), ("t", "sell", Pc + 5, 9.0),
                      ("t", "buy", Pc + 3, 11.0), ("t", "buy", Pc, 4.0), ("t", "buy_cap_est", 1200.0, 30.0)],
                     columns=["delivery_start", "side", "price", "mw"])
    r = split_flows(prod, o, own_signed=-7.0)
    want = dict(sell_mkt=15.0, sell_lim=0.0, buy_lim=13.0, buy_mkt=30.0, others=30 + 13 - 15 - 0)
    chk("split market/limit/own", all(abs(r[k] - v) < 1e-9 for k, v in want.items()),
        f"{ {k: round(r[k], 3) for k in want} } vs {want}")
    # 3) real data: curve clearing reproduces the logged live DA; own fill subtraction leaves no negative limit flow
    tf = load_tf()
    m = tf.da_log.notna()
    hit = float((np.abs(tf.da_curve[m] - tf.da_log[m]) < 1e-3).mean())
    chk("live curves clear to logged DA", hit > 0.99, f"{hit:.4f} of {int(m.sum())} hours")
    neg = float(((tf.buy_lim < -0.5) | (tf.sell_lim < -0.5)).mean())
    chk("own fill found in team limit flow", neg < 0.01, f"share of hours with negative others-limit side {neg:.4f}")
    print("SELF-CHECK", "PASS" if ok else "FAIL")
    return ok


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=14)
    ap.add_argument("--lag", type=int, default=2)
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--refresh", action="store_true")
    ap.add_argument("--self-check", action="store_true")
    a = ap.parse_args()
    if a.self_check:
        sys.exit(0 if self_check() else 1)
    tf = load_tf(a.refresh)
    if a.report:
        OUT.mkdir(exist_ok=True)
        s = report(tf)
        (OUT / "flow_report.md").write_text(s)
        print(s)
        return
    print(show(tf, a.days, a.lag))


if __name__ == "__main__":
    main()
