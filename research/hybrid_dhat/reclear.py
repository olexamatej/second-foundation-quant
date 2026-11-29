"""Re-clear the v2rs-style book with different D-hat on real R2 curves. Run on the VM: python reclear.py <dir> <out.parquet> [nproc]
<dir> holds impact.py (copy of bot/impact.py), the curves/joined/prod_extras1/own_positions parquets."""
from __future__ import annotations
import sys, os
os.environ.setdefault("OMP_NUM_THREADS", "1")
from multiprocessing import Pool
import numpy as np, pandas as pd
D = sys.argv[1] if len(sys.argv) > 1 else "."
sys.path.insert(0, D)
import impact as imp

K_REAL, OFF, WEAK_OFF, WEAK_S, FRAC, N, LO, HI, MIN_TR = 0.0195, 20.0, 10.0, 13.0, 0.5, 10, -500.0, 1200.0, 1.0


def tranches(s, d, q, n, off):
    if q <= 0 or n < 1:
        return []
    sgn = 1.0 if s > 0 else -1.0
    m = max(1, min(n, int(q // MIN_TR)))
    vol = np.floor(q / m * 1000) / 1000
    if vol <= 0:
        return []
    return [(round(float(min(HI, max(LO, d + sgn * (abs(s) - 2 * K_REAL * (i - 0.5) * q / m + off)))), 2), float(vol)) for i in range(1, m + 1)]


def book(s, d, cap):
    """v2rs ladder (strategy_v2rs.ladder, n=10). Returns (side, [(limit, vol)], q_total)."""
    if not (np.isfinite(s) and np.isfinite(d)) or s == 0 or cap <= 0:
        return None
    q = min(cap, abs(s) / (2 * K_REAL))
    na = min(N, max(1, round(N * FRAC)))
    off = WEAK_OFF if abs(s) < WEAK_S else OFF
    out = tranches(s, d, q * FRAC, na, off)
    if na < N:
        out += tranches(s, d, q * (1 - FRAC), N - na, 0.0)
    if not out:
        return None
    return ("buy" if s > 0 else "sell"), out, q


def clear_book(price, supply, demand, side, orders):
    """Multi-order generalisation of impact.clear_with_order. orders=[(limit or None, vol)]. Returns (p, total filled MW)."""
    price, supply, demand = map(lambda x: np.asarray(x, float), (price, supply, demand))
    lims = [(np.inf if side == "buy" else -np.inf) if l is None else float(l) for l, _ in orders]
    vols = np.array([v for _, v in orders], float)
    for l in set(lims):
        if np.isfinite(l):
            price, supply, demand = imp._insert_level(price, supply, demand, l)
    lims = np.array(lims)
    if side == "buy":
        ours = np.array([vols[lims >= x].sum() for x in price])
        p, q = imp.clear(price, supply, demand + ours)
        if not np.isfinite(p):
            return p, 0.0
        full = vols[lims > p].sum()
        eq = vols[lims == p].sum()
        if eq == 0:
            return p, float(full)
        k = int(np.searchsorted(price, p))
        dt = demand + ours
        above = dt[k + 1] if k + 1 < len(price) else 0.0
        at = dt[k] - above
        return p, float(full + eq * (np.clip((q - above) / at, 0, 1) if at > 0 else 0.0))
    ours = np.array([vols[lims <= x].sum() for x in price])
    p, q = imp.clear(price, supply + ours, demand)
    if not np.isfinite(p):
        return p, 0.0
    full = vols[lims < p].sum()
    eq = vols[lims == p].sum()
    if eq == 0:
        return p, float(full)
    k = int(np.searchsorted(price, p))
    st = supply + ours
    below = st[k - 1] if k > 0 else 0.0
    at = st[k] - below
    return p, float(full + eq * (np.clip((q - below) / at, 0, 1) if at > 0 else 0.0))


def remove_own(price, supply, demand, net, da):
    supply, demand = supply.copy(), demand.copy()
    if net > 0:  # we bought net MW: our bids counted at prices <= our limit (>= DA); remove at <= DA, push outward
        demand[price <= da + 1e-9] -= net
        demand = np.minimum.accumulate(np.maximum(demand, 0))
    elif net < 0:
        supply[price >= da - 1e-9] -= -net
        supply = np.minimum.accumulate(np.maximum(supply, 0)[::-1])[::-1]
    return supply, demand


def work(days):
    j = J[J.day.isin(days)]
    t0, t1 = pd.Timestamp(min(days), tz="UTC"), pd.Timestamp(max(days), tz="UTC") + pd.Timedelta(days=1)
    c = pd.read_parquet(f"{D}/day_ahead_curves.parquet", filters=[("delivery_utc", ">=", t0), ("delivery_utc", "<", t1)])
    groups = {k: g.sort_values("price_eur_mwh") for k, g in c.groupby("delivery_utc")}
    rows = []
    for r in j.itertuples():
        g = groups[r.delivery_utc]
        P, S0, De0 = g.price_eur_mwh.to_numpy(), g.cumulative_supply_mw.to_numpy(), g.cumulative_demand_mw.to_numpy()
        base_p = imp.clear(P, S0, De0)[0]
        net = OWN.get(r.delivery_utc, 0.0)
        S1, De1 = remove_own(P, S0, De0, net, r.da)
        # residual check: re-insert our removed fill as limit at DA
        if net != 0:
            chk, _ = clear_book(P, S1, De1, "buy" if net > 0 else "sell", [(r.da, abs(net))])
        else:
            chk = imp.clear(P, S1, De1)[0]
        real = r.da + r.spread
        for curve, (S, De) in (("clean", (S1, De1)), ("asis", (S0, De0))):
            for sname, sh in (("final", r.prod_S_final), ("struct", r.prod_s_struct)):
                for dname, dh in (("a", r.prod_dhat), ("a2", r.prod_dhat + (0.0 if not np.isfinite(r.dbias) else r.dbias)), ("b", r.cr_da_pred), ("c", None)):
                    for cap in (60, 180):
                        rec = dict(delivery_utc=r.delivery_utc, day=r.day, curve=curve, S=sname, D=dname, cap=cap, da=r.da, real=real,
                                   base_p=base_p, chk_p=chk, own_net=net)
                        if not np.isfinite(sh) or sh == 0:
                            rec.update(side=0, q=0.0, filled=0.0, new_da=np.nan)
                        else:
                            sgn = 1 if sh > 0 else -1
                            q = min(cap, abs(sh) / (2 * K_REAL))
                            if dname == "c":
                                orders, side = [(None, q)], ("buy" if sgn > 0 else "sell")
                            else:
                                b = book(sh, dh, cap)
                                if b is None:
                                    rec.update(side=0, q=0.0, filled=0.0, new_da=np.nan); rows.append(rec); continue
                                side, orders, q = b
                                q = sum(v for _, v in orders)
                            p, f = clear_book(P, S, De, side, orders)
                            rec.update(side=sgn, q=q, filled=f, new_da=p)
                        rows.append(rec)
    return pd.DataFrame(rows)


J = pd.read_parquet(f"{D}/joined_hourly.parquet")
J["delivery_utc"] = pd.to_datetime(J.delivery_utc, utc=True).astype("datetime64[us, UTC]")
X = pd.read_parquet(f"{D}/prod_extras1.parquet")[["delivery_utc", "dbias"]]
J = J.merge(X, on="delivery_utc", how="left")
own = pd.read_parquet(f"{D}/own_positions.parquet")
OWN = dict(zip(own.delivery_utc, own.net_energy_mwh.where(own.available, 0.0)))
if __name__ == "__main__":
    days = sorted(J.day.unique())
    nproc = int(sys.argv[3]) if len(sys.argv) > 3 else 8
    chunks = [days[i::nproc * 4] for i in range(nproc * 4)]
    if os.environ.get("SMOKE"):
        chunks = [days[:2]]
    with Pool(nproc) as pool:
        out = pd.concat(pool.map(work, chunks, chunksize=1), ignore_index=True)
    out.to_parquet(sys.argv[2])
    print(out.shape)
