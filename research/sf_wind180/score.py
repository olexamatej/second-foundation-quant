"""Gate 2 (trading, 180 MW β 0.10) and the official round 2 re-score for the frozen sf_refit26 `wind` arm (PREREG.md).
Book and re-clear as research/sf_refit26/score.py book "180" (cf.py / load.py imported from there, unchanged), with
k_RT ∈ {0.0087, 0.02, 0.028} and per-hour nets kept for the R2V6 crowd stress. No API, no bot/ edits (β set in-process).

  score.py           -> /tmp/sfwind180/days.parquet (per day, per arm, per k: pnl and per-hour nets) + tables
  score.py --table   -> tables from the cached days.parquet"""
import glob, gzip, json, sys
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "research/sf_refit26"))
import cf  # noqa: E402  (sf_refit26 vendored copy, unchanged)
sh = cf.sh
from evaluate import clear_book, remove  # noqa: E402
from bot import strategy_v2rs as rs, strategy_v2rd as rd, strategy as live  # noqa: E402

D = Path("/tmp/sfwind180")
OFF = D / "r2off/full-official"
ARMS = ("frozen", "wind")
BETAS = {"b10": 0.10, "b05": 0.05}  # b10 = registered book; b05 = current live, information only
CAP, KS, K0 = 180.0, (0.0087, 0.02, 0.028), 0.02
PRIMARY_END = "2026-08-17"  # sf_refit26 day set (PREREG); later days reported separately


def official_market():
    out = {}
    for f in sorted(OFF.glob("2*.json.gz")):
        d = json.loads(gzip.decompress(f.read_bytes()))
        for r in d["market"]:
            out[pd.Timestamp(r["delivery_start"]).tz_convert("UTC")] = r
    return out


def reclear(bk, cv, settle_of, day, live_fn):
    """cf.reclear with the k grid, returning per-hour pnl[k] and net (MWh) per book."""
    res = {v: {"net": np.zeros(24), **{K: np.zeros(24) for K in KS}} for v in bk}
    for h in range(24):
        t = day + pd.Timedelta(hours=h)
        settle = settle_of(t)
        if t not in cv or settle is None:
            continue
        rm, net_live = live_fn(h)
        c0 = remove(cv[t], rm)
        for v, b in bk.items():
            ob = b.get(h, [])
            if not ob:
                continue
            da, fills = clear_book(c0, ob)
            net = sum(f if sd == "buy" else -f for (sd, _, _), f in zip(ob, fills))
            res[v]["net"][h] = net
            for K in KS:
                res[v][K][h] = net * (settle + K * net_live - K * net - da)
    return res


def build():
    from load import days_frame, contaminated
    F0 = pd.concat([pd.read_parquet(ROOT / "data/sf_mayjun/feats25.parquet"), pd.read_parquet(ROOT / "data/sf_shadow/feats.parquet")])
    F0 = F0[~F0.index.duplicated(keep="last")].sort_index()
    sp_s = sh.realised_spreads()
    P = {}
    for a in ARMS:
        S = pd.read_parquet(D / f"arm_{a}.parquet")
        F = F0.loc[F0.index.intersection(S.index)].copy()
        F["on"], F["d_hat"] = S.on.reindex(F.index), S.d_hat.reindex(F.index)
        p = sh.Panel(F, sp_s); p.store = F.on.copy()
        P[a] = p
    days = sorted(set.intersection(*[set(p.days) for p in P.values()]))
    import livedata as ld
    _, mk, _ = ld.round_data()
    om = official_market()
    lo26, kn = cf.live_orders26(), cf.krejzac_net()
    _, H, _ = days_frame("2026-06-01"); bad = contaminated(H)
    kn26 = {}
    for f in glob.glob(str(ROOT / "data/krejzac/days/2026-*.json")):
        d = json.loads(Path(f).read_text())
        if d["day"] in bad:
            for h in d["hours"]:
                kn26[(d["day"], int(h["hour_utc"]))] = float(h.get("our_net_mwh") or 0.0)
    n, lo, hi = 10, -500.0, 1200.0
    rows = []
    for day in days:
        ds = str(day.date())
        hrs = [day + pd.Timedelta(hours=h) for h in range(24)]
        spr = sp_s.reindex(hrs)
        if spr.isna().any():
            continue
        gate = sh.gate_of(day); da = sh.known_da(day)
        row = {"day": ds, "second_writer": ds in bad, "official": all(t in om for t in hrs)}
        books = {(a, b): {} for a in P for b in BETAS}
        qs = {(a, b): np.zeros(24) for a in P for b in BETAS}
        for a, p in P.items():
            S = p.S(day); f = p.F[p.F.index.floor("D") == day]
            b, nb = rd.bias(da, gate, p.F.d_hat[p.F.index < day].to_dict())
            if nb < rd.MIN_HOURS or not np.isfinite(b) or abs(b) > rd.MAX_ABS_BIAS:
                b = 0.0
            row[f"{a}_S"] = [float(S[t]) for t in hrs]
            for t in hrs:
                if t.hour in sh.NIGHT_OFF_UTC:
                    continue
                s = float(S[t])
                if not np.isfinite(s) or s == 0:
                    continue
                ref = float(f.at[t, "d_hat"] + b)
                for bn, beta in BETAS.items():
                    live.SIZE_BETA = beta
                    qs[(a, bn)][t.hour] = np.sign(s) * min(CAP, beta * abs(s) / (2 * sh.K_REAL))
                    books[(a, bn)][t.hour] = live.beta_ladder(s, ref, CAP, n, lo, hi, rs.ladder)
        for (a, bn), q in qs.items():
            row[f"{a}_{bn}_px"] = float((q * spr.to_numpy() - 0.02 * q * q).sum())
            if row["official"]:
                osp = np.array([om[t]["spread_eur_mwh"] for t in hrs])
                row[f"{a}_{bn}_pxoff"] = float((q * osp - 0.02 * q * q).sum())
        cv = cf.curves(ds)
        if cv is not None:
            if ds >= "2026" and ds not in bad:
                def live_fn(h, ds=ds):
                    lv = lo26.get((ds, h), [])
                    return [(sd, pr, mw) for sd, pr, mw, _ in lv], sum(fl if sd == "buy" else -fl for sd, _, _, fl in lv)
            else:
                src = kn if ds < "2026" else kn26

                def live_fn(h, ds=ds, src=src):
                    q = src.get((ds, h), 0.0)
                    return ([("buy", np.inf, q)] if q > 0 else [("sell", -np.inf, -q)] if q < 0 else []), q
            for tag, settle_of in (("rc", lambda t: float(mk[t]["settlement_price_eur_mwh"]) if t in mk else None),
                                   ("rcoff", lambda t: float(om[t]["settlement_price_eur_mwh"]) if t in om else None)):
                if tag == "rcoff" and not row["official"]:
                    continue
                res = reclear(books, cv, settle_of, day, live_fn)
                for (a, bn), r in res.items():
                    row[f"{a}_{bn}_{tag}_net"] = r["net"].tolist()
                    for K in KS:
                        row[f"{a}_{bn}_{tag}_{K}"] = float(r[K].sum())
        rows.append(row)
        if len(rows) % 100 == 0:
            print(ds, flush=True)
    live.SIZE_BETA = 0.05
    R = pd.DataFrame(rows)
    R.to_parquet(D / "days.parquet")
    return R


def crowd_frame():
    c = pd.read_parquet(ROOT / "research/sf_r5_nh/out/hours.parquet")
    return {(r.day, int(r.hour)): float(r.crowd) for r in c.itertuples()}


def stats(d, days):
    d = pd.Series(np.asarray(d, float), index=pd.to_datetime(days)).dropna()
    if len(d) < 3:
        return dict(n=len(d))
    m = d.groupby(d.index.strftime("%Y-%m")).sum()
    cum = d.cumsum()
    return dict(n=len(d), sum=d.sum() / 1e3, mean=d.mean(), t=d.mean() / d.std() * np.sqrt(len(d)),
                ex5=d.sort_values().iloc[:-5].sum() / 1e3, mpos=int((m > 0).sum()), mneg=int((m < 0).sum()),
                sharpe=d.mean() / d.std() * np.sqrt(365), maxdd=(cum.cummax() - cum).max() / 1e3)


def fmt(s):
    if "sum" not in s:
        return f"n{s['n']}"
    return (f"n{s['n']} Δ{s['sum']:+.0f}k ({s['mean']:+.0f}/d) t{s['t']:+.2f} ex5{s['ex5']:+.0f}k m{s['mpos']}+/{s['mneg']}- "
            f"SR{s['sharpe']:+.2f} DD{s['maxdd']:.0f}k")


def stressed(R, a, bn, tag, K, m, crowd):
    """Per-day pnl with realised shifted by −(m−1)·0.029·crowd_h (R2V6); NaN on days without full crowd coverage."""
    out = []
    for _, r in R.iterrows():
        base = r[f"{a}_{bn}_{tag}_{K}"]
        if m == 1.0:
            out.append(base); continue
        c = [crowd.get((r.day, h)) for h in range(24)]
        if any(x is None for x in c):
            out.append(np.nan); continue
        out.append(base - (m - 1) * 0.029 * float(np.dot(np.asarray(c), np.asarray(r[f"{a}_{bn}_{tag}_net"]))))
    return np.array(out)


def table(R):
    crowd = crowd_frame()
    pr = R[R.day <= PRIMARY_END]
    print(f"primary days {len(pr)} ({pr.day.min()}..{pr.day.max()}), re-cleared {pr['frozen_b10_rc_0.02'].notna().sum()}, "
          f"second-writer {pr.second_writer.sum()}, official-covered {pr.official.sum()}; later days {len(R) - len(pr)}")
    win = {"2025": pr.day < "2026", "2026": pr.day >= "2026", "all": pr.day > ""}
    res = {}
    for bn in BETAS:
        print(f"\n=== 180 MW {bn} (b10 registered; b05 info) — control frozen re-clear k0.02: "
              f"{pr[f'frozen_{bn}_rc_0.02'].sum() / 1e3:.0f}k, arm {pr[f'wind_{bn}_rc_0.02'].sum() / 1e3:.0f}k")
        for m in (1.0, 1.7, 2.5):
            for K in KS:
                d = stressed(pr, "wind", bn, "rc", K, m, crowd) - stressed(pr, "frozen", bn, "rc", K, m, crowd)
                for w, msk in win.items():
                    s = stats(d[msk.to_numpy()], pr.day[msk])
                    res[(bn, m, K, w)] = s
                    print(f"  x{m} k{K} {w:4s} {fmt(s)}")
    # mean €/day levels at the primary point
    for a in ARMS:
        for w, msk in win.items():
            x = pr.loc[msk, f"{a}_b10_rc_0.02"]
            print(f"level {a} b10 k0.02 {w}: {x.mean():+.0f} €/day (n {len(x)})")
    # official
    o = pr[pr.official]
    d_rc = o["wind_b10_rcoff_0.02"] - o["frozen_b10_rcoff_0.02"]
    d_rc_ld = o["wind_b10_rc_0.02"] - o["frozen_b10_rc_0.02"]
    d_px = o["wind_b10_pxoff"] - o["frozen_b10_pxoff"]
    print(f"\n=== official round 2 window {o.day.min()}..{o.day.max()} (n {len(o)})")
    print("  re-clear, official settlement k0.02:", fmt(stats(d_rc, o.day)))
    print("  re-clear, rebuilt settlement k0.02 :", fmt(stats(d_rc_ld, o.day)))
    print("  fixed-price proxy, official spread :", fmt(stats(d_px, o.day)))
    print(f"  levels official re-clear: frozen {o['frozen_b10_rcoff_0.02'].mean():+.0f}/d, wind {o['wind_b10_rcoff_0.02'].mean():+.0f}/d")
    later = R[R.day > PRIMARY_END]
    if len(later):
        d = later["wind_b10_rc_0.02"] - later["frozen_b10_rc_0.02"]
        print(f"\n=== later days {later.day.min()}..{later.day.max()} (not in primary): re-cleared {d.notna().sum()}:", fmt(stats(d, later.day)),
              "| proxy:", fmt(stats(later.wind_b10_px - later.frozen_b10_px, later.day)))
    # verdict
    g = lambda m, K, w: res[("b10", m, K, w)]
    c1 = (g(1.0, K0, "2025")["sum"] > 0 and g(1.0, K0, "2026")["sum"] > 0) or g(1.0, K0, "all")["t"] >= 1.8
    c2 = g(1.0, K0, "all")["ex5"] > 0
    c3 = all(g(m, K, "all")["sum"] >= 0 for m in (1.7, 2.5) for K in KS)
    off = d_rc.sum() > 0
    print(f"\nGate 2: halves-or-t {c1}, ex5 {c2}, stress {c3} -> {c1 and c2 and c3}; official Δ>0 {off}")


if __name__ == "__main__":
    R = pd.read_parquet(D / "days.parquet") if "--table" in sys.argv else build()
    table(R)
