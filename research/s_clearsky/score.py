"""Score pre-registered H1-H3 (from cs.py x.parquet) via the t_solar_hunt harness logic: proxy K .0195/.03, reclear, placebo."""
import json, sys, importlib.util
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[1]
spec = importlib.util.spec_from_file_location("rc", ROOT / "research/rhat_mm_verify/reclear.py")
rc = importlib.util.module_from_spec(spec); spec.loader.exec_module(rc)
x = pd.read_parquet(HERE / "x.parquet")
CFG = ["H1_KBIN", "H2_DISP", "H3_SHOU"]
tt = lambda q: q.mean() / q.std() * np.sqrt(len(q)) if len(q) > 2 else np.nan

def proxy(dq, K):
    return (dq * x.s - K * dq * (x.q0 + dq)).groupby(x.day).sum()

def stats(p):
    p = p.dropna()
    if len(p) < 5: return "n/a"
    ex5 = p.drop(p.nlargest(5).index).mean()
    return f"{p.mean():7.0f} t{tt(p):5.2f} n{len(p):4d} ex5 {ex5:6.0f} worst {p.min():7.0f}"

def table(name, p):
    p = p[p.index.str[:7].isin(p.index.str[:7])]
    sel = {"R2": p[p.index < "2026-11-23"], "R3": p[p.index >= "2026-11-23"],
           "S26": p[(p.index >= "2026-04-01") & (p.index < "2026-10-01")],
           "S27": p[(p.index >= "2027-04-01") & (p.index < "2027-10-01")],
           "M28": p[p.index >= "2028-03-01"], "N60": p[-60:]}
    m = p.groupby(p.index.str[:7]).sum()
    z = (tt(sel["R2"]) + tt(sel["R3"])) / np.sqrt(2); zs = (tt(sel["S26"]) + tt(sel["S27"])) / np.sqrt(2)
    print(f"{name:10s} ALL {stats(p)}")
    for k, v in sel.items(): print(f"{'':10s} {k:3s} {stats(v)}")
    print(f"{'':10s} months+ {(m > 0).sum()}/{len(m)}  z_comb(R2,R3) {z:.2f}  z_summers {zs:.2f}")

mode = sys.argv[1] if len(sys.argv) > 1 else "proxy"
if mode == "proxy":
    for K in (0.0195, 0.03):
        print(f"===== linear proxy K={K}")
        for c in CFG: table(c, proxy(x[c], K))
    print("===== placebo K .0195: circular day shifts of dq (20)")
    for c in CFG:
        real = proxy(x[c], 0.0195); M = x.pivot_table(index="day", columns="h", values=c, aggfunc="first").fillna(0)
        res = []
        for sh in range(30, 630, 30):
            Ms = pd.DataFrame(np.roll(M.to_numpy(), sh, 0), index=M.index, columns=M.columns).stack()
            dq = pd.Series(Ms.reindex(list(zip(x.day, x.h))).to_numpy(), index=x.index).fillna(0)
            dq = (x.q0 + dq).clip(-x.capm, x.capm) - x.q0
            res.append(proxy(dq, 0.0195).mean())
        res = np.array(res); print(f"{c:10s} real {real.mean():6.0f} placebo {res.mean():6.0f} sd {res.std():5.0f} rank {(res >= real.mean()).sum()}/20")
else:
    books, nets = rc.own_books(); cf = rc.curves()
    full = pd.concat([pd.read_csv(f"/tmp/sfk/{f}", usecols=["delivery_utc", "market.day_ahead_price_eur_mwh"]) for f in ["full_r2.csv", "full_r3.csv"]])
    full["t"] = pd.to_datetime(full.delivery_utc, utc=True)
    da = full.drop_duplicates("t").set_index("t")["market.day_ahead_price_eur_mwh"]
    X = x.drop_duplicates(["day", "h"]).set_index(["day", "h"]); rows = []
    for day, f in sorted(cf.items()):
        if day not in books: continue
        for pr in json.loads(Path(f).read_text())["products"]:
            t = pd.Timestamp(pr["delivery_start"]).tz_convert("UTC"); h = t.hour
            if (day, h) not in X.index or t not in da.index: continue
            r = X.loc[(day, h)]
            if not np.isfinite(r.s) or all(abs(float(r[c])) < 0.1 for c in CFG): continue
            pp = np.asarray(pr["price_eur_mwh"], float); S = np.asarray(pr["cumulative_supply_mw"], float); D = np.asarray(pr["cumulative_demand_mw"], float)
            live = books[day].get(h, []); Sb, Db = rc.strip(pp, S, D, live); rt = da[t] + r.s
            q, cp = rc.reclear(pp, Sb, Db, live); rec = dict(day=day, h=h, base=q * (rt - cp))
            for c in CFG:
                dq = float(r[c]); o = live + ([] if abs(dq) < 0.1 else [("buy", 1200.0, dq)] if dq > 0 else [("sell", -500.0, -dq)])
                q2, cp2 = rc.reclear(pp, Sb, Db, o); rec[c] = q2 * (rt - cp2) - rec["base"]
            rows.append(rec)
    R = pd.DataFrame(rows); R.to_parquet(HERE / "reclear.parquet")
    alld = pd.Index(sorted(d for d in cf if d in books))
    print("===== exact re-clear on curves, delta vs live book")
    for c in CFG: table(c, R.groupby("day")[c].sum().reindex(alld, fill_value=0.0))
