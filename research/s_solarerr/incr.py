"""Pre-registered increments (see sig.py docstring): dq = -40*cap/180 * e_hat (GW), h 7-17, clip +-40*cap/180, |q0+dq|<=cap.
Scoring copied from t_solar_hunt/incr.py: exact re-clear on curves + linear proxy K 0.0195/0.03 + circular day-shift placebo."""
import importlib.util, json, os, sys
from pathlib import Path
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
spec = importlib.util.spec_from_file_location("rc", ROOT / "research/rhat_mm_verify/reclear.py")
rc = importlib.util.module_from_spec(spec); spec.loader.exec_module(rc)

x = pd.read_parquet(HERE / "sig.parquet"); x["q0"] = x.q0
x["capm"] = np.where(x.day < "2026-11-23", 60.0, 180.0)
x["q0"] = x.q0.fillna(0.0)
G = 40.0 * x.capm / 180.0


def mk(sig, hours, sign):
    dq = (sign * G * sig).where(x.h.between(*hours)).fillna(0.0)
    dq = dq.clip(-G, G)
    return (x.q0 + dq).clip(-x.capm, x.capm) - x.q0


CFG = {"M1_STACK_RG": mk(x["M1"], (7, 17), -1), "M2_B3_COND": mk(x["M2"], (7, 17), -1),
       "M3_SHIFT": mk(x["M3"], (7, 17), -1)}
for k, v in CFG.items():
    x[k] = v


def proxy(dq, K):
    return (dq * x.s - K * dq * (x.q0 + dq)).groupby(x.day).sum()


def stats(p):
    p = p.dropna()
    if len(p) < 5:
        return "n/a"
    ex5 = p.drop(p.nlargest(5).index).mean()
    return f"{p.mean():8.0f} t{p.mean() / p.std() * np.sqrt(len(p)):5.2f} n{len(p):4d} ex5 {ex5:7.0f} worst {p.min():7.0f}"


def table(name, p):
    r2, r3 = p[p.index < "2026-11-23"], p[p.index >= "2026-11-23"]
    m = p.groupby(p.index.str[:7]).sum()
    t = lambda q: q.mean() / q.std() * np.sqrt(len(q)) if len(q) > 2 else np.nan
    z = (t(r2) + t(r3)) / np.sqrt(2)
    print(f"{name:22s} ALL {stats(p)}\n{'':22s} R2  {stats(r2)}\n{'':22s} R3  {stats(r3)}\n{'':22s} N60 {stats(p[-60:])}"
          f"\n{'':22s} months+ {(m > 0).sum()}/{len(m)}  z_comb {z:.2f}")
    return z


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "proxy"
    if mode == "proxy":
        for K in (0.0195, 0.03):
            print(f"===== linear proxy K={K}")
            for c in CFG:
                table(f"{c}", proxy(x[c], K))
        # placebo: circular shift of dq by day (keep hour), 20 shifts 30..600 days
        print("===== placebo (K 0.0195): real vs circular day shifts")
        days = sorted(x.day.unique()); di = {d: i for i, d in enumerate(days)}
        for c in CFG:
            real = proxy(x[c], 0.0195).mean()
            M = x.pivot(index="day", columns="h", values=c)
            res = []
            for sh in range(30, 630, 30):
                Ms = pd.DataFrame(np.roll(M.to_numpy(), sh, axis=0), index=M.index, columns=M.columns)
                dq = pd.Series([Ms.at[a, b] for a, b in zip(x.day, x.h)], index=x.index).fillna(0)
                dq = (x.q0 + dq).clip(-x.capm, x.capm) - x.q0
                res.append(proxy(dq, 0.0195).mean())
            res = np.array(res)
            print(f"{c:16s} real {real:7.0f}  placebo mean {res.mean():7.0f} sd {res.std():6.0f}  rank {int((res >= real).sum())}/{len(res)}")
    else:  # exact re-clear on curves
        books, nets = rc.own_books(); cf = rc.curves()
        full = pd.concat([pd.read_csv(f"/tmp/sfk/{f}", usecols=["delivery_utc", "market.day_ahead_price_eur_mwh"])
                          for f in ["full_r2.csv", "full_r3.csv"]])
        full["t"] = pd.to_datetime(full.delivery_utc, utc=True)
        da = full.drop_duplicates("t").set_index("t")["market.day_ahead_price_eur_mwh"]
        X = x.set_index(["day", "h"])
        rows = []
        for day, f in sorted(cf.items()):
            if day not in books:
                continue
            prods = json.loads(Path(f).read_text())["products"]
            for pr in prods:
                t = pd.Timestamp(pr["delivery_start"]).tz_convert("UTC"); h = t.hour
                if not 7 <= h <= 17 or (day, h) not in X.index or t not in da.index:
                    continue
                r = X.loc[(day, h)]
                if not np.isfinite(r.s):
                    continue
                pp = np.asarray(pr["price_eur_mwh"], float)
                S = np.asarray(pr["cumulative_supply_mw"], float); D = np.asarray(pr["cumulative_demand_mw"], float)
                live = books[day].get(h, [])
                Sb, Db = rc.strip(pp, S, D, live)
                rt = da[t] + r.s
                q, cp = rc.reclear(pp, Sb, Db, live)
                rec = dict(day=day, h=h, base=q * (rt - cp))
                for c in CFG:
                    dq = float(r[c])
                    o = live + ([] if abs(dq) < 0.1 else [("buy", 1200.0, dq)] if dq > 0 else [("sell", -500.0, -dq)])
                    q2, cp2 = rc.reclear(pp, Sb, Db, o)
                    rec[c] = q2 * (rt - cp2) - rec["base"]
                rows.append(rec)
        R = pd.DataFrame(rows); R.to_parquet(HERE / "reclear.parquet")
        print("===== exact re-clear on curves, delta vs live book, h 7-17")
        for c in CFG:
            table(c, R.groupby("day")[c].sum())
