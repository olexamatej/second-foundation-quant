"""Decode every team's orders from released live day-ahead curves and attribute them to teams.

Usage (read-only; GET data first with fetch.py):
  uv run python -I research/orders_decode/decode.py --day 2025-07-28            # tables
  uv run python -I research/orders_decode/decode.py --day 2025-07-28 --csv out  # + CSVs
  uv run python -I research/orders_decode/decode.py --self-check [--days N]     # PASS/FAIL vs ground truth

Market structure (zero-team history, all 17 544 h, research/orders_decode/market_sets.json):
- flexible demand bids at the SAME 552 on-grid prices every hour; inflexible load bids 1200 (cap);
- renewable supply sits on 30 fixed on-grid prices in [-18.8, -0.4]; thermal steps are off-grid, >= 4.75 MW,
  and a unit's price repeats over the day's hours.
Team orders therefore show up as:
- sell: price <= -500 (market sell), on-grid price outside the renewable set, or an off-grid price present in
  <= MAX_THERMAL_HOURS hours of the day with step <= cap (a thermal-looking price that repeats is 'ambig');
- buy: any price < 1200 outside the 552-price demand set; buys AT 1200 merge with load and are recovered only
  through PnL attribution ('+cap' option).
Fill: price-better steps fully, the marginal step gets V - (volume strictly better) (pro-rata if merged).
Attribution: per team-day, choose per hour one signed filled quantity from {0, +cap, -cap, every decoded
step's fill (capped)} and require sum_h q_h*spread_h == published PnL (|err| < TOL). Meet-in-the-middle over
12+12 hours; a solution is 'unique' when exactly one distinct position vector matches.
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
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))
from bot.impact import clear  # noqa: E402
from fetch import curves_path, teams_path  # noqa: E402

SETS = json.loads((HERE / "market_sets.json").read_text())
DSET = np.array(SETS["demand_prices"])
REN = np.array(SETS["renewable_prices"])
CAP_PRICE, FLOOR_PRICE = 1200.0, -500.0
MAX_THERMAL_HOURS = 4
MERGE_MW = 15.0
EFM_MAX = 0.02  # accept a match as attribution only if chance matches expected < 2 %
TOL = 5e-11  # EUR (+2e-15*|PnL|); published PnL reproduces to <5e-13, a {0,+-cap}^24 space has ~0.01 chance matches
OUR_TEAM = "bahnaci.cz"
MITM_MAX = 25_000_000  # max combos per half


# ---------------------------------------------------------------- extraction (pure)
def _in(p: np.ndarray, ref: np.ndarray) -> np.ndarray:
    i = np.clip(np.searchsorted(ref, p), 0, len(ref) - 1)
    j = np.clip(i - 1, 0, len(ref) - 1)
    return (np.abs(ref[i] - p) < 1e-6) | (np.abs(ref[j] - p) < 1e-6)


def _ongrid(p: np.ndarray) -> np.ndarray:
    return np.abs(p * 10 - np.round(p * 10)) < 1e-6


def product_steps(pr: dict) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    p = np.asarray(pr["price_eur_mwh"], float)
    S = np.asarray(pr["cumulative_supply_mw"], float)
    D = np.asarray(pr["cumulative_demand_mw"], float)
    return p, S, D, np.diff(S, prepend=0.0), D - np.r_[D[1:], 0.0]


def extract_day(products: list[dict], cap_mw: float) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (orders, hours). orders: hour, side, price, step_mw, fill_mw, kind. hours: hour, da, vol, d_cap."""
    per = {pd.Timestamp(pr["delivery_start"]).hour: product_steps(pr) for pr in products}
    # how many hours each off-grid supply price appears in (thermal units repeat)
    cnt: dict[float, int] = {}
    for p, S, D, dS, dD in per.values():
        for x in np.round(p[(dS > 1e-9) & ~_ongrid(p)], 4):
            cnt[x] = cnt.get(x, 0) + 1
    # market demand at each fixed price, by hour (to spot team buys merged into a market price)
    dm: dict[int, pd.Series] = {}
    for h, (p, S, D, dS, dD) in per.items():
        m = (dD > 1e-9) & (p < CAP_PRICE - 1e-9) & _in(p, DSET)
        dm[h] = pd.Series(dD[m], index=np.round(p[m], 4)).groupby(level=0).sum()
    dmf = pd.DataFrame(dm).reindex(columns=sorted(dm)).fillna(0.0)
    nb_max = pd.concat([dmf.shift(1, axis=1), dmf.shift(-1, axis=1)]).groupby(level=0).max()
    nb_mean = pd.concat([dmf.shift(1, axis=1), dmf.shift(-1, axis=1)]).groupby(level=0).mean()
    rows, hrs = [], []
    for h, (p, S, D, dS, dD) in sorted(per.items()):
        P, V = clear(p, S, D)
        hrs.append(dict(hour=h, da=P, vol=V, d_cap=float(dD[p >= CAP_PRICE - 1e-9].sum())))
        on = _ongrid(p)
        ren = _in(p, REN)
        dmk = _in(p, DSET)
        Sb = np.r_[0.0, S[:-1]]  # supply strictly below each price
        Da = np.r_[D[1:], 0.0]   # demand strictly above each price
        for k in np.where(dS > 1e-9)[0]:
            x, st = p[k], dS[k]
            if x <= FLOOR_PRICE + 1e-9:
                kind = "market"
            elif on[k]:
                if ren[k] and x > FLOOR_PRICE:
                    continue
                kind = "limit"
            else:
                c = cnt.get(round(x, 4), 0)
                if st > cap_mw * 12 + 1e-6:  # far bigger than any plausible team stack -> thermal
                    continue
                if c <= MAX_THERMAL_HOURS and st <= 2 * cap_mw + 1e-6:  # <= 2 teams at one price; bigger = thermal
                    kind = "limit"
                elif st <= cap_mw + 1e-6:
                    kind = "ambig"
                else:
                    continue
            fill = st if x < P - 1e-9 else (float(np.clip(V - Sb[k], 0, st)) if abs(x - P) < 1e-9 else 0.0)
            rows.append((h, "sell", x, st, fill, kind))
        for k in np.where(dD > 1e-9)[0]:
            x, st = p[k], dD[k]
            if x >= CAP_PRICE - 1e-9:
                continue
            kind = "limit"
            if dmk[k]:
                # market price: team buy only if the step jumps > MERGE_MW over both neighbouring hours
                # (history: excess over neighbour max <= 13.7 MW in 397k obs, 99.99 % < 5.6)
                xr = round(x, 4)
                if not (st - nb_max.at[xr, h] > MERGE_MW):
                    continue
                kind = "merged"
                full = st
                st = float(st - nb_mean.at[xr, h])  # team part, estimate
                fill = st if x > P + 1e-9 else (float(np.clip(V - Da[k], 0, full)) * st / full if abs(x - P) < 1e-9 else 0.0)
                rows.append((h, "buy", x, st, fill, kind))
                continue
            fill = st if x > P + 1e-9 else (float(np.clip(V - Da[k], 0, st)) if abs(x - P) < 1e-9 else 0.0)
            rows.append((h, "buy", x, st, fill, kind))
    orders = pd.DataFrame(rows, columns=["hour", "side", "price", "step_mw", "fill_mw", "kind"])
    return orders, pd.DataFrame(hrs)


# ---------------------------------------------------------------- attribution (pure)
def hour_options(orders: pd.DataFrame, cap_mw: float, tier: str) -> list[np.ndarray]:
    """Signed filled MWh one team could hold in each hour.

    tier 'cap'  : {0, +cap, -cap}               (full-size teams; 3^24 space, ~0 false matches)
    tier 's20'  : {0, +20, -20}                 (teams that did NOT scale with the cap)
    tier 'exact': {0, +-cap} + every exactly-known decoded fill (partial/marginal/smaller sizes), capped
    """
    if tier == "cap":
        return [np.array([-cap_mw, 0.0, cap_mw])] * 24
    if tier == "s20":
        return [np.array([-20.0, 0.0, 20.0])] * 24
    out = []
    for h in range(24):
        o = orders[(orders.hour == h) & (orders.fill_mw > 1e-9) & (orders.kind != "merged") & (orders.kind != "ambig")]
        v = {0.0, cap_mw, -cap_mw}
        for r in o.itertuples():
            sg = 1 if r.side == "buy" else -1
            if r.step_mw <= cap_mw + 1e-6:
                v.add(round(sg * r.fill_mw, 9))
            elif r.fill_mw < r.step_mw - 1e-6:  # merged marginal step: a full-cap member gets a pro-rata share
                v.add(round(sg * cap_mw * r.fill_mw / r.step_mw, 9))
        out.append(np.array(sorted(v)))
    return out


def _enum(opts: list[np.ndarray], spread: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """All combos of the given hours: (pnl, mixed-radix code)."""
    pn = np.zeros(1)
    code = np.zeros(1, dtype=np.int64)
    for o, s in zip(opts, spread):
        k = len(o)
        pn = (pn[:, None] + (o * s)[None, :]).ravel()
        code = (code[:, None] * k + np.arange(k)[None, :]).ravel()
    return pn, code


def _decode(code: int, opts: list[np.ndarray]) -> list[float]:
    out = []
    for o in reversed(opts):
        code, r = divmod(int(code), len(o))
        out.append(float(o[r]))
    return out[::-1]


def search(targets: list[float], opts: list[np.ndarray], spread: np.ndarray, max_sol: int = 20) -> list[list[np.ndarray] | None]:
    """For each target PnL: distinct hourly position vectors q with |sum q*spread - target| < TOL (None = too big)."""
    zero = np.abs(spread) < 1e-9  # PnL says nothing about these hours -> NaN in the answer
    opts = [np.array([0.0]) if z else o for o, z in zip(opts, zero)]
    n = len(opts)
    sizes = np.array([len(o) for o in opts], float)
    cum = np.cumsum(np.log(sizes))
    cut = int(np.searchsorted(cum, cum[-1] / 2)) + 1
    A, B = list(range(cut)), list(range(cut, n))
    if np.prod(sizes[A]) > MITM_MAX or np.prod(sizes[B]) > MITM_MAX:
        return [None] * len(targets)
    oa, ob = [opts[i] for i in A], [opts[i] for i in B]
    pa, ca = _enum(oa, spread[A])
    pb, cb = _enum(ob, spread[B])
    sb = np.argsort(pb, kind="stable")
    pbs, cbs = pb[sb], cb[sb]
    # expected number of chance matches: N_combos * 2*tol * pdf(target) (normal approx of the sum)
    mu = sum(float(np.mean(o * x)) for o, x in zip(opts, spread))
    var = sum(float(np.var(o * x)) for o, x in zip(opts, spread))
    ncomb = float(np.prod(sizes))
    res = []
    for t in targets:
        tol = TOL + 2e-15 * abs(t)
        efm = ncomb * 2 * tol * np.exp(-0.5 * (t - mu) ** 2 / max(var, 1e-9)) / np.sqrt(2 * np.pi * max(var, 1e-9))
        need = t - pa
        lo = np.searchsorted(pbs, need - tol)
        hi = np.searchsorted(pbs, need + tol)
        hit = np.where(hi > lo)[0]
        sols = {}
        for i in hit[: max_sol * 5]:
            for j in range(lo[i], min(hi[i], lo[i] + max_sol)):
                q = np.array(_decode(ca[i], oa) + _decode(cbs[j], ob))
                q[zero] = np.nan
                sols[tuple(np.round(np.nan_to_num(q, nan=1e9), 6))] = q
        res.append(Sols(sols.values(), efm=efm))
    return res


class Sols(list):
    """List of solutions + expected chance-match count of the search space (efm)."""
    def __init__(self, it=(), efm: float = 0.0):
        super().__init__(it)
        self.efm = efm


def attribute_day(targets: list[float], orders: pd.DataFrame, cap_mw: float, spread: np.ndarray) -> list[tuple[str, list]]:
    """Tiered search: first tier with >= 1 match wins. Returns (tier, solutions) per target."""
    tiers = ["cap"] + (["s20"] if abs(cap_mw - 20) > 1e-9 else []) + ["exact"]
    out: list[tuple[str, list] | None] = [None] * len(targets)
    for tier in tiers:
        todo = [i for i, o in enumerate(out) if o is None]
        if not todo:
            break
        r = search([targets[i] for i in todo], hour_options(orders, cap_mw, tier), spread)
        for i, sols in zip(todo, r):
            if sols:
                out[i] = (tier if sols.efm < EFM_MAX else f"{tier}~weak", sols)
            elif sols is None and tier == "exact":
                out[i] = ("too_big", [])
    return [o if o is not None else ("none", []) for o in out]


def kind_solve(res: list[dict], orders: pd.DataFrame, cap_mw: float, own: list[dict] | None = None) -> dict[str, dict[str, float]]:
    """Per side, which attributed teams used MARKET orders (sell <= -500 / buy at 1200) vs limits.

    Assumes one order kind per team and side for the day. Sell: sum_{t sells at h, market} |q_t(h)| + slack_h
    == MW decoded at <= -500 in h. Buy: sum_{t buys at h, limit} q_t(h) + slack_h == decoded filled limit-buy MW.
    slack_h in [0, cap * #unattributed]. Brute force over 2^n kind vectors. Returns {side: {team: share of feasible
    solutions in which the team is MARKET}} (1.0/0.0 = identified, NaN = infeasible).
    """
    att = [(r["team"], np.nan_to_num(r["q"])) for r in res if r["q"] is not None and not (own and r["is_us"])]
    n_un = sum(1 for r in res if r["q"] is None)
    out = {}
    # our own orders are known from the VM log: take them out of the right-hand side
    own_mkt_sell = np.zeros(24)
    own_lim_buy = np.zeros(24)
    own_q = np.zeros(24)
    for o in own or []:
        h = int(o["hour"])
        if o["side"] == "sell" and o["price"] <= FLOOR_PRICE + 1e-9:
            own_mkt_sell[h] += o["filled"]
        if o["side"] == "buy" and o["price"] < CAP_PRICE - 1e-9:
            own_lim_buy[h] += o["filled"]
        own_q[h] += o["filled"] * (1 if o["side"] == "buy" else -1)
    fs = orders[(orders.side == "sell") & (orders.fill_mw > 1e-9) & (orders.kind != "ambig")]
    tot_sell = fs.groupby("hour").fill_mw.sum().reindex(range(24), fill_value=0).values
    att_sell = sum(np.clip(-q, 0, None) for _, q in att) + np.clip(-own_q, 0, None) if att else np.zeros(24)
    unatt_sell = np.clip(tot_sell - att_sell, 0, None)  # MW sold by unattributed teams, exact
    for side, sg in (("sell", -1), ("buy", 1)):
        ts = [(t, np.clip(sg * q, 0, None)) for t, q in att if (sg * q > 1e-9).any()]
        if not ts:
            out[side] = {}
            continue
        Q = np.array([q for _, q in ts])  # n x 24 MW on this side
        o = orders[(orders.side == side) & (orders.fill_mw > 1e-9) & (orders.kind != "ambig")]
        if side == "sell":
            rhs = o[o.price <= FLOOR_PRICE + 1e-9].groupby("hour").fill_mw.sum().reindex(range(24), fill_value=0).values - own_mkt_sell
            slack_max = unatt_sell + 1e-6
        else:
            rhs = o.groupby("hour").fill_mw.sum().reindex(range(24), fill_value=0).values - own_lim_buy
            slack_max = np.full(24, cap_mw * n_un + 1e-6)
        n = len(ts)
        if n > 22:
            out[side] = {t: np.nan for t, _ in ts}
            continue
        feas = np.zeros(n)
        nf = 0
        for start in range(0, 1 << n, 1 << 16):
            codes = np.arange(start, min(start + (1 << 16), 1 << n))
            X = ((codes[:, None] >> np.arange(n)[None, :]) & 1).astype(float)  # 1 = market
            K = X if side == "sell" else 1 - X  # members of the rhs class
            slack = rhs[None, :] - K @ Q
            ok = ((slack > -1e-3) & (slack < slack_max[None, :] + 1e-3)).all(1)
            nf += int(ok.sum())
            feas += X[ok].sum(0)
        out[side] = {t: (feas[i] / nf if nf else np.nan) for i, (t, _) in enumerate(ts)}
        out[side]["_n_feasible"] = nf
    return out


def resolve(res: list[dict], orders: pd.DataFrame, cap_mw: float) -> pd.DataFrame:
    """Assign decoded steps (filled AND unfilled) to teams by constraint propagation.

    Every step unit (step_mw/cap slots of `cap`, else 1) belongs to one team. A filled unit with fill v at (h, side)
    can only belong to a team whose attributed position is that v; an unfilled unit only to a team NOT filled on that
    side at h (flat or opposite side); unattributed teams are eligible for anything. A buy of +cap with no filled buy
    unit left is the hidden 1200 bucket (market buy). Rows: team, hour, side, filled_mw, price (NaN = ambiguous),
    cands (distinct candidate prices), certain.
    """
    att = {r["team"]: r["q"] for r in res if r["q"] is not None}
    unatt = [r["team"] for r in res if r["q"] is None]
    rows = []
    for (h, side), g in orders[orders.kind != "ambig"].groupby(["hour", "side"]):
        sg = 1 if side == "buy" else -1
        units = []  # [price, kind, value]  value = signed filled mw of the unit, 0 if unfilled
        for r in g.itertuples():
            full = r.fill_mw >= r.step_mw - 1e-6
            k = max(1, int(round(r.step_mw / cap_mw))) if (r.step_mw > cap_mw + 1e-6 and (full or r.fill_mw < 1e-9)) else 1
            v = (min(r.fill_mw, cap_mw) if full or k == 1 else cap_mw * r.fill_mw / r.step_mw) if r.fill_mw > 1e-9 else 0.0
            if r.fill_mw > 1e-9 and k == 1 and r.step_mw > cap_mw + 1e-6:
                v = cap_mw * r.fill_mw / r.step_mw
            units += [[r.price, r.kind, sg * v]] * k
        # eligibility
        elig = []
        for u in units:
            if abs(u[2]) > 1e-9:
                e = [t for t, q in att.items() if not np.isnan(q[h]) and abs(q[h] - u[2]) < 1e-6]
            else:
                e = [t for t, q in att.items() if np.isnan(q[h]) or sg * q[h] < 1e-9]
            elig.append(set(e) | set(unatt))
        # teams that need a filled unit here
        need = {t: q[h] for t, q in att.items() if not np.isnan(q[h]) and sg * q[h] > 1e-9}
        cand: dict[str, set] = {t: set() for t in need}
        for u, e in zip(units, elig):
            for t in e:
                if t in cand and abs(u[2] - need[t]) < 1e-6:
                    cand[t].add(round(u[0], 4))
        for t, x in need.items():
            c = cand[t]
            if side == "buy" and abs(x - cap_mw) < 1e-6:
                c = c | {CAP_PRICE}
            px = next(iter(c)) if len(c) == 1 else np.nan
            rows.append(dict(team=t, hour=h, side=side, filled_mw=abs(x), price=px, n_cand=len(c),
                             cands=",".join(f"{v:g}" for v in sorted(c)[:6]), certain=len(c) == 1))
        # unfilled units held by exactly one eligible (attributed, no unattributed) team -> certain limit price
        for u, e in zip(units, elig):
            if abs(u[2]) < 1e-9 and len(e) == 1 and not unatt:
                rows.append(dict(team=next(iter(e)), hour=h, side=side, filled_mw=0.0, price=u[0], n_cand=1,
                                 cands=f"{u[0]:g}", certain=True))
    # hours with +cap buys but no buy step at all -> 1200
    seen = {(r["team"], r["hour"], r["side"]) for r in rows}
    for t, q in att.items():
        for h, x in enumerate(q):
            if not np.isnan(x) and abs(x) > 1e-9 and (t, h, "buy" if x > 0 else "sell") not in seen:
                ok = x > 0 and abs(x - cap_mw) < 1e-6
                rows.append(dict(team=t, hour=h, side="buy" if x > 0 else "sell", filled_mw=abs(x),
                                 price=CAP_PRICE if ok else np.nan, n_cand=1 if ok else 0,
                                 cands="1200" if ok else "", certain=ok))
    out = pd.DataFrame(rows, columns=["team", "hour", "side", "filled_mw", "price", "n_cand", "cands", "certain"])
    out["kind"] = np.where(out.price.isna(), "?", np.where((out.price <= FLOOR_PRICE + 1e-9) | (out.price >= CAP_PRICE - 1e-9), "market", "limit"))
    return out.sort_values(["team", "hour", "side"]).reset_index(drop=True)


# ---------------------------------------------------------------- I/O edges
def load_day(day: str) -> tuple[list[dict], dict]:
    cp = curves_path(day)
    tp = teams_path(day)
    if not cp or not tp.exists():
        raise SystemExit(f"missing data for {day}: run research/orders_decode/fetch.py")
    return json.loads(cp.read_text())["products"], json.loads(tp.read_text())


def decode_day(day: str) -> dict:
    products, tj = load_day(day)
    cap = float(tj["cap_mw"])
    orders, hrs = extract_day(products, cap)
    th = pd.DataFrame(tj["hours"]).sort_values("hour_utc")
    spread = th.spread_eur_mwh.to_numpy(float)
    tj_teams = tj["teams"]
    att = attribute_day([float(t["pnl_eur"]) for t in tj_teams], orders, cap, spread)
    res = []
    for t, (tier, sols) in zip(tj_teams, att):
        status = tier if len(sols) == 1 else (f"{tier}:amb{len(sols)}" if sols else tier)
        res.append(dict(team=t["team_name"], is_us=t["is_us"], pnl=t["pnl_eur"], status=status,
                        q=sols[0] if len(sols) == 1 else None, n_sol=len(sols)))
    own = None
    lp = ROOT / "data" / "orders_decode" / "pnl.jsonl"
    if lp.exists():
        own = _our_log().get(day, {}).get("hours")
    return dict(day=day, cap=cap, orders=orders, hours=hrs, teams_json=tj, spread=spread, res=res, own=own)


def report(dd: dict, csv_dir: str | None = None) -> None:
    orders, cap = dd["orders"], dd["cap"]
    print(f"# {dd['day']}  cap {cap:g} MW  decoded steps {len(orders)} "
          f"(limit {int((orders.kind=='limit').sum())}, market-sell {int((orders.kind=='market').sum())}, "
          f"ambig {int((orders.kind=='ambig').sum())})")
    tab = resolve(dd["res"], orders, cap)
    st = pd.Series([r["status"] for r in dd["res"]]).value_counts().to_dict()
    print("attribution:", st)
    summ = []
    for r in dd["res"]:
        q = r["q"]
        if q is None:
            summ.append(dict(team=r["team"], status=r["status"], pnl=round(r["pnl"]), net_mwh=None))
            continue
        sub = tab[tab.team == r["team"]] if len(tab) else tab
        summ.append(dict(team=r["team"], status=r["status"], pnl=round(r["pnl"]), net_mwh=round(float(np.nansum(q)), 1),
                         buy_h=int((q > 0).sum()), sell_h=int((q < 0).sum()),
                         full_cap_h=int((np.abs(np.abs(q) - cap) < 1e-6).sum()),
                         certain_h=int(sub.certain.sum()), market_h=int(((sub.kind == "market") & sub.certain).sum()),
                         limit_h=int(((sub.kind == "limit") & sub.certain).sum()),
                         med_lim_px=round(float(sub[(sub.kind == "limit") & sub.certain].price.median()), 2)
                         if ((sub.kind == "limit") & sub.certain).any() else None))
    ks = kind_solve(dd["res"], orders, cap, dd.get("own"))
    for r in summ:
        for side in ("sell", "buy"):
            v = ks.get(side, {}).get(r["team"])
            r[f"mkt_{side}"] = None if v is None else (round(v, 2) if v == v else "infeas")
    print(f"kind solve: feasible kind vectors sell={ks.get('sell', {}).get('_n_feasible')} "
          f"buy={ks.get('buy', {}).get('_n_feasible')} (1 = market, 0 = limit, between = ambiguous)")
    print(pd.DataFrame(summ).drop(columns=["certain_h", "market_h", "limit_h", "med_lim_px"], errors="ignore").to_string(index=False))
    # hourly aggregate of OTHER teams (decoded limit+market-sell fills, cap buys only via attribution)
    h = orders.assign(sgn=np.where(orders.side == "buy", 1, -1) * orders.fill_mw)
    agg = h[h.kind != "ambig"].groupby("hour").sgn.sum().reindex(range(24), fill_value=0.0)
    us = next((r for r in dd["res"] if r["is_us"]), None)
    ours = pd.Series(us["q"] if us and us["q"] is not None else np.zeros(24), index=range(24))
    if dd.get("own"):  # exact own position from the VM log beats attribution
        q = np.zeros(24)
        for o in dd["own"]:
            q[int(o["hour"])] += o["filled"] * (1 if o["side"] == "buy" else -1)
        ours = pd.Series(q, index=range(24))
    # hidden 1200 buys: attributed +cap buys beyond the filled buy steps of that hour
    attr_cap = np.zeros(24)
    for hh in range(24):
        n_buy = sum(1 for r in dd["res"] if r["q"] is not None and not np.isnan(r["q"][hh]) and r["q"][hh] > 1e-9)
        fb = orders[(orders.hour == hh) & (orders.side == "buy") & (orders.fill_mw > 1e-9)]
        units = float(np.ceil(fb.fill_mw / cap - 1e-6).sum())
        tot = sum(r["q"][hh] for r in dd["res"] if r["q"] is not None and not np.isnan(r["q"][hh]) and r["q"][hh] > 1e-9)
        attr_cap[hh] = max(0.0, tot - fb.fill_mw.sum()) if n_buy > units else 0.0
    flow = pd.DataFrame(dict(curve_net=agg.values, ours=ours.values, cap_buys_attr=attr_cap,
                             others_net=agg.values - ours.values + attr_cap, da=dd["hours"].da.values,
                             spread=dd["spread"]), index=range(24)).round(1)
    print("\nhourly net flow of other teams (MW, + = buy):")
    print(flow.T.to_string())
    if csv_dir:
        p = Path(csv_dir)
        p.mkdir(parents=True, exist_ok=True)
        tab.to_csv(p / f"team_orders_{dd['day']}.csv", index=False)
        orders.to_csv(p / f"steps_{dd['day']}.csv", index=False)
        flow.to_csv(p / f"flow_{dd['day']}.csv")
        pd.DataFrame(summ).to_csv(p / f"teams_{dd['day']}.csv", index=False)
    if len(tab):
        print("\nteam x hour x side x MW x limit price (attributed; price NaN = several candidates, see cands):")
        print(tab.to_string(index=False, max_rows=400))


# ---------------------------------------------------------------- self-check
def _our_log() -> dict[str, dict]:
    p = ROOT / "data" / "orders_decode" / "pnl.jsonl"
    rows = {}
    for line in p.read_text().splitlines():
        r = json.loads(line)
        rows[r["day"]] = r
    return rows


def self_check(n_days: int) -> bool:
    ok_all = True
    log = _our_log()
    days = sorted(d for d in log if curves_path(d) and teams_path(d).exists())[-n_days:]
    # 1) clearing reconstruction vs published DA
    errs, nh = [], 0
    rec_tot = rec_hit = fill_bad = rec_merged = 0
    att_true = att_unique = att_n = att_big = bench_n = bench_ok = null_hits = null_weak = own_weak = 0
    rec_coll = fill_shared = att_wrong = att_nrep = 0
    for d in days:
        products, tj = load_day(d)
        cap = float(tj["cap_mw"])
        orders, hrs = extract_day(products, cap)
        th = pd.DataFrame(tj["hours"]).sort_values("hour_utc")
        errs.append(np.abs(hrs.da.values - th.day_ahead_price_eur_mwh.values).max())
        nh += len(hrs)
        # 2) recall: every own order decoded, with exact fill
        own = log[d]["hours"]
        q_true = np.zeros(24)
        for o in own:
            h = int(o["hour"])
            q_true[h] += o["filled"] if o["side"] == "buy" else -o["filled"]
            if o["price"] >= CAP_PRICE:
                continue
            rec_tot += 1
            m = orders[(orders.hour == h) & (orders.side == o["side"]) & (np.abs(orders.price - o["price"]) < 1e-6)
                       & (orders.kind != "ambig")]
            if not len(m):
                # an own step at a price the fundamental grid also uses (flex demand / renewables)
                # is indistinguishable from the curve: count it, it is a known blind spot
                grid = DSET if o["side"] == "buy" else REN
                rec_coll += bool(np.isclose(grid, o["price"], atol=1e-6).any())
            if len(m):
                rec_hit += 1
                r = m.iloc[0]
                if r.kind == "merged":
                    rec_merged += 1
                    continue
                f = r.fill_mw * (o["mw"] / r.step_mw)
                # marginal (partially filled) step: the published curve is rounded to 0.001 MW
                marginal = 1e-6 < r.fill_mw < r.step_mw - 1e-6
                if abs(f - o["filled"]) > (1e-3 if marginal else 1e-4):
                    # shared marginal step: the exchange's split between owners is not visible in the curve
                    if r.step_mw > o["mw"] + 1e-6:
                        fill_shared += 1
                    else:
                        fill_bad += 1
        # 3) attribution recovers our own position vector from our published PnL
        spread = th.spread_eur_mwh.to_numpy(float)
        us = next(t for t in tj["teams"] if t["is_us"])
        full = cap * spread.sum()
        bench = [t for t in tj["teams"] if not t["is_us"] and min(abs(t["pnl_eur"] - full), abs(t["pnl_eur"] + full)) < 1e-6]
        tg = [float(us["pnl_eur"])] + [float(t["pnl_eur"]) for t in bench] + [float(us["pnl_eur"]) + 0.1234567]
        att = attribute_day(tg, orders, cap, spread)
        tier, sols = att[0]
        # our true vector is representable only if every hour is 0 / +-cap (/ +-20): with a ladder
        # (60 MW phase) it is not, then the test is that no WRONG vector is returned as unique
        lv = np.abs(q_true)
        rep = bool(np.all(np.isclose(lv, 0) | np.isclose(lv, cap) | np.isclose(lv, 20)))
        hit = any(np.allclose(np.where(np.isnan(x), q_true, x), q_true, atol=1e-6) for x in sols)
        if rep:
            att_n += 1
            att_big += tier == "too_big"
            att_true += hit
            att_unique += hit and len(sols) == 1
        else:
            att_nrep += 1
            att_wrong += len(sols) == 1 and not hit and not tier.endswith("weak")
        for t, (tier_b, sb) in zip(bench, att[1:-1]):
            want = np.full(24, cap if abs(t["pnl_eur"] - full) < 1e-6 else -cap)
            bench_n += 1
            bench_ok += len(sb) == 1 and np.allclose(np.where(np.isnan(sb[0]), want, sb[0]), want)
        null_hits += len(att[-1][1]) if not att[-1][0].endswith("weak") else 0
        null_weak += len(att[-1][1]) if att[-1][0].endswith("weak") else 0
        own_weak += tier.endswith("weak")
    def line(name, ok, msg):
        nonlocal ok_all
        ok_all &= ok
        print(f"[{'PASS' if ok else 'FAIL'}] {name}: {msg}")
    line("clearing", max(errs) < 1e-4, f"{nh} h on {len(days)} days, max |DA_rec - DA_pub| = {max(errs):.2e}")
    miss = rec_tot - rec_hit
    line("recall own orders", miss - rec_coll == 0 and rec_hit >= 0.98 * rec_tot,
         f"{rec_hit}/{rec_tot} own limit orders decoded ({rec_merged} only as 'merged' into a market price); "
         f"{miss} missed, of them {rec_coll} on a fundamental grid price (blind spot), {miss - rec_coll} unexplained")
    ex = rec_hit - rec_merged
    line("fill own orders", fill_bad == 0 and fill_shared <= 0.01 * max(ex, 1),
         f"{ex - fill_bad - fill_shared}/{ex} exact-step fills match the log (|err|<1e-4 MW, marginal step <1e-3 = curve rounding); "
         f"{fill_shared} on a marginal step shared with another team (split invisible), {fill_bad} wrong")
    line("attribution own team", att_n == 0 or att_true >= 0.8 * att_n,
         f"true 24h position vector recovered from published PnL on {att_true}/{att_n} representable days "
         f"(unique {att_unique}, of them ~weak {own_weak}, too_big {att_big})")
    line("no false own attribution", att_wrong == 0,
         f"{att_wrong} wrong unique vectors on {att_nrep} ladder days (own vector not 0/+-cap/+-20)")
    line("attribution full-side teams", bench_n == 0 or bench_ok == bench_n,
         f"{bench_ok}/{bench_n} team-days with PnL == +-cap*sum(spread) recovered as unique all-cap vectors")
    line("null target (spurious matches)", null_hits <= max(1, att_n // 20),
         f"{null_hits} accepted matches for {att_n} fake targets (own PnL + 0.1234567 EUR); "
         f"{null_weak} more flagged ~weak (efm >= {EFM_MAX})")
    # 4) false positives on zero-team history: no team orders exist there
    H = next((ROOT / "data" / "history").iterdir())
    fp = fpmw = hh = 0
    for m in ["2023-03", "2023-09", "2024-01", "2024-06", "2024-11"]:
        c = pd.read_parquet(H / "day_ahead_curves" / f"{m}.parquet")
        for day, g in c.groupby(c.delivery_utc.dt.date):
            prods = [dict(delivery_start=str(t), price_eur_mwh=x.price_eur_mwh.tolist(),
                          cumulative_supply_mw=x.cumulative_supply_mw.tolist(),
                          cumulative_demand_mw=x.cumulative_demand_mw.tolist()) for t, x in g.groupby("delivery_utc")]
            for cap in (20.0, 60.0, 180.0):
                o, _ = extract_day(prods, cap)
                o = o[o.kind == "limit"]
                fp += len(o)
                fpmw += o.fill_mw.sum()
                hh += len(prods)
    line("false positives (history)", fp / hh < 0.02, f"{fp} spurious 'limit' steps in {hh} zero-team hours "
         f"(caps 20+60+180), filled {fpmw:.0f} MW total")
    print("SELF-CHECK", "PASS" if ok_all else "FAIL")
    return ok_all


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--day")
    ap.add_argument("--csv")
    ap.add_argument("--self-check", action="store_true")
    ap.add_argument("--days", type=int, default=40)
    a = ap.parse_args()
    if a.self_check:
        sys.exit(0 if self_check(a.days) else 1)
    report(decode_day(a.day), a.csv)


if __name__ == "__main__":
    main()
