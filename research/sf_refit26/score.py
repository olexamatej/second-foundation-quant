"""Score the PREREG arms against the rebuilt frozen book (PREREG.md). No API.
Book per arm: Ŝ' = arm Ŝ_v2r + v2rb drift (on the arm's own Ŝ store) + frozen thermal; limits off the arm's D̂ + v2rd
bias (arm's D̂ store); 10 orders, hours 06–23. Two books (PREREG amendment 1): `60` = rs.ladder 60 MW; `180` =
bot/strategy.beta_ladder (β 0.10, cap 180). Re-clear = cf.reclear (cf.py/load.py vendored from the archive deleted in 6d5dfea; K 0.0195);
our settled orders removed from the curve (2026 clean days: pnl.jsonl orders; 2025 and second-writer days: krejzac net).
  score.py            -> /tmp/sfrefit26/days.parquet, then the table (out_score.txt)"""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]
import cf  # noqa: E402  (vendored, this directory)
sh = cf.sh
from bot import strategy_v2rs as rs, strategy_v2rd as rd, strategy as live  # noqa: E402
assert live.SIZE_BETA == 0.10

D = Path("/tmp/sfrefit26")
ARMS = ["frozen", "w1", "w2", "wind", "prov"]
BOOKS = {"60": 60.0, "180": 180.0}
SMALL = ("wind", "prov")  # Tier B allowed
K = 0.0195
WIN = {"25H1": ("2025-01-10", "2025-06-30"), "25H2": ("2025-07-01", "2025-12-31"),
       "26H1": ("2026-01-01", "2026-05-31"), "NEW": ("2026-06-01", "2099-01-01")}


def second_writer_days():
    from load import days_frame, contaminated
    _, H, _ = days_frame("2026-06-01")
    return contaminated(H)


def build():
    F0 = pd.concat([pd.read_parquet(ROOT / "data/sf_mayjun/feats25.parquet"), pd.read_parquet(ROOT / "data/sf_shadow/feats.parquet")])
    F0 = F0[~F0.index.duplicated(keep="last")].sort_index()
    sp_s = sh.realised_spreads()
    P = {}
    for a in ARMS:
        S = pd.read_parquet(D / f"arm_{a}.parquet")
        F = F0.loc[F0.index.intersection(S.index)].copy()
        F["on"], F["d_hat"] = S.on.reindex(F.index), S.d_hat.reindex(F.index)
        p = sh.Panel(F, sp_s); p.store = F.on.copy()  # drift on the arm's own Ŝ history
        P[a] = p
    days = sorted(set.intersection(*[set(p.days) for p in P.values()]))
    import livedata as ld
    _, mk, _ = ld.round_data()
    lo26, kn, bad = cf.live_orders26(), cf.krejzac_net(), second_writer_days()
    kn26 = {}
    import glob
    for f in glob.glob(str(ROOT / "data/krejzac/days/2026-*.json")):
        d = json.loads(Path(f).read_text())
        if d["day"] in bad:
            for h in d["hours"]:
                kn26[(d["day"], int(h["hour_utc"]))] = float(h.get("our_net_mwh") or 0.0)
    lim, n, lo, hi = cf.DEF26, 10, -500.0, 1200.0
    rows = []
    for day in days:
        ds = str(day.date())
        hrs = [day + pd.Timedelta(hours=h) for h in range(24)]
        spr = sp_s.reindex(hrs)
        if spr.isna().any():
            continue
        gate = sh.gate_of(day); da = sh.known_da(day)
        row = {"day": ds, "second_writer": ds in bad}
        books = {(a, b): {} for a in P for b in BOOKS}
        for a, p in P.items():
            S = p.S(day); f = p.F[p.F.index.floor("D") == day]
            b, nb = rd.bias(da, gate, p.F.d_hat[p.F.index < day].to_dict())
            if nb < rd.MIN_HOURS or not np.isfinite(b) or abs(b) > rd.MAX_ABS_BIAS:
                b = 0.0
            prox = dict.fromkeys(BOOKS, 0.0)
            for t in hrs:
                if t.hour in sh.NIGHT_OFF_UTC:
                    continue
                s = float(S[t])
                if not np.isfinite(s) or s == 0:
                    continue
                ref = float(f.at[t, "d_hat"] + b)
                for bn, cap in BOOKS.items():
                    q = np.sign(s) * min(cap, abs(s) / (2 * sh.K_REAL) * (live.SIZE_BETA if bn == "180" else 1.0))
                    prox[bn] += q * spr[t] - 0.02 * q * q
                    books[(a, bn)][t.hour] = rs.ladder(s, ref, cap, n, lo, hi) if bn == "60" else \
                        live.beta_ladder(s, ref, cap, n, lo, hi, rs.ladder)
            for bn in BOOKS:
                row[f"{a}_{bn}_px"] = prox[bn]
            row[f"{a}_drift"] = p.drift(day)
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
            res = cf.reclear(books, cv, mk, day, live_fn)
            for a in ARMS:
                for bn in BOOKS:
                    row[f"{a}_{bn}_rc"] = float(res[(a, bn)][K].sum())
        rows.append(row)
        if len(rows) % 100 == 0:
            print(ds, flush=True)
    R = pd.DataFrame(rows)
    R.to_parquet(D / "days.parquet")
    return R


def st(d):
    d = d.dropna()
    if len(d) < 3:
        return dict(n=len(d), sum=np.nan, t=np.nan, ex5=np.nan)
    return dict(n=len(d), sum=d.sum() / 1e3, t=d.mean() / d.std() * np.sqrt(len(d)), ex5=d.sort_values().iloc[:-5].sum() / 1e3)


def table(R):
    ov = json.loads((ROOT / "data/krejzac/overview_all.json").read_text())
    drv = {r["day"]: r.get("dominant_driver") for r in ov["daily"]}
    R = R.copy()
    R["wind"] = R.day.map(drv) == "wind"
    print(f"days {len(R)} ({R.day.min()}..{R.day.max()}), re-clear {R.frozen_60_rc.notna().sum()}, proxy fallback "
          f"{R.frozen_60_rc.isna().sum()}, second-writer days {R.second_writer.sum()}, krejzac wind days {R.wind.sum()}")
    pd.set_option("display.width", 300); pd.set_option("display.max_columns", 30)
    passed = {}
    for bn in BOOKS:
        for a in ARMS:  # primary per day: re-clear where curves exist, else proxy
            R[f"{a}_{bn}_pr"] = R[f"{a}_{bn}_rc"].where(R[f"{a}_{bn}_rc"].notna(), R[f"{a}_{bn}_px"])
        c0 = f"frozen_{bn}"
        print(f"\n=== book {bn} MW{' beta 0.10' if bn == '180' else ''}: control (frozen rebuilt) primary "
              f"{R[c0 + '_pr'].sum() / 1e3:.0f}k, re-clear {R[c0 + '_rc'].sum() / 1e3:.0f}k, proxy {R[c0 + '_px'].sum() / 1e3:.0f}k")
        rows = []
        for a in ARMS[1:]:
            d = R[f"{a}_{bn}_pr"] - R[c0 + "_pr"]
            al, px = st(d), st(R[f"{a}_{bn}_px"] - R[c0 + "_px"])
            sub = {k: st(d[(R.day >= lo) & (R.day <= hi)]) for k, (lo, hi) in WIN.items()}
            z = sum(s["t"] for s in sub.values()) / 2.0
            wd, nw = st(d[R.wind]), st(d[~R.wind & R.day.isin(drv)])
            A = al["t"] >= 2 and al["ex5"] > 0 and all(s["t"] > -2 for s in sub.values()) and sub["NEW"]["sum"] >= 0
            B = a in SMALL and z >= 2 and al["t"] > 0 and all(s["t"] > -2 for s in sub.values()) \
                and min(s["sum"] for s in sub.values()) >= -0.5 * abs(al["sum"])
            passed[(a, bn)] = A or B
            rows.append(dict(arm=a, all=f"{al['sum']:+.0f}k t{al['t']:+.2f}", ex5=f"{al['ex5']:+.0f}k",
                             **{k: f"{s['sum']:+.0f}k t{s['t']:+.2f}" for k, s in sub.items()},
                             proxy=f"{px['sum']:+.0f}k t{px['t']:+.2f}", wind_days=f"{wd['sum']:+.0f}k t{wd['t']:+.2f}",
                             other=f"{nw['sum']:+.0f}k t{nw['t']:+.2f}", z=round(z, 2), A=A, B=B))
        print(pd.DataFrame(rows).set_index("arm").to_string())
        c = R[~R.second_writer]  # robustness: drop second-writer days
        print("excluding second-writer days (n=%d):" % len(c),
              {a: "%+.0fk t%+.2f" % tuple(st(c[f'{a}_{bn}_pr'] - c[c0 + '_pr'])[k] for k in ("sum", "t")) for a in ARMS[1:]})
    print("\nPASS (both books):", {a: passed[(a, "60")] and passed[(a, "180")] for a in ARMS[1:]})


if __name__ == "__main__":
    R = pd.read_parquet(D / "days.parquet") if "--table" in sys.argv else build()
    table(R)
