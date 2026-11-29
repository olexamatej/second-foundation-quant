"""Score s_fc_blend: summers by exact re-clear (k 0.02/0.028), placebo (circular day shift 5..59 step 3), 2028 linear proxy."""
import importlib.util, json, sys
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path("/home/dev/projects/personal/second-foundation-quant")
NAMES = ["B14h", "BEST7h", "B28"]
R = pd.read_parquet("/tmp/sfk/fcb_reclear.parquet"); d = pd.read_parquet("/tmp/sfk/fcb_legs.parquet")
W = [("S26", "2026-05-06", "2026-10-01"), ("S27", "2027-04-01", "2027-10-01")]


def daily(n, k, R=R):
    q, cp = R[n + "|q"], R[n + "|cp"]; return (q * (R.rt - k * (q - R.q_own) - cp)).groupby(R.day).sum()


def st(x):
    x = x.dropna(); t = x.mean() / x.std() * np.sqrt(len(x))
    return x.mean(), t, x.sort_values().iloc[:-5].mean(), len(x)


print("== exact re-clear, Δ vs OWN, EUR/day")
TS = {}
for k in (0.02, 0.028):
    base = daily("OWN", k)
    for n in NAMES:
        x = daily(n, k) - base; ts = []; s = []
        for lab, a, b in W:
            m, t, e5, nn = st(x[(x.index >= a) & (x.index < b)]); ts.append(t); s.append(f"{lab} n{nn} {m:+7,.0f} t{t:+5.2f} ex5 {e5:+7,.0f}")
        z = sum(ts) / np.sqrt(2); TS[(n, k)] = (ts, z)
        print(f"k{k} {n:7s} " + " | ".join(s) + f" | z {z:+.2f}")

# 2028 linear proxy: Δ = q·(s − K·(n + q)) + K·0 (own net n from team.net_energy_mwh), 180 MW
print("\n== 2028 proxy 04-20..05-28 (linear, K 0.0195 / 0.03), Δ EUR/day")
m = (d.day >= "2028-04-20") & (d.day < "2028-05-29") & d.s.notna() & d.n.notna()
for K in (0.0195, 0.03):
    for n in NAMES:
        q = np.clip(d.loc[m, "n"] + d.loc[m, n], -180, 180) - d.loc[m, "n"]
        x = (q * (d.loc[m, "s"] - K * (d.loc[m, "n"] + q)) + K * 0).groupby(d.loc[m, "day"]).sum()
        mm, t, e5, nn = st(x); print(f"K{K} {n:7s} n{nn} {mm:+7,.0f} t{t:+5.2f} ex5 {e5:+7,.0f}")

if "placebo" in sys.argv:
    spec = importlib.util.spec_from_file_location("rc", ROOT / "research/rhat_mm_verify/reclear.py")
    rc = importlib.util.module_from_spec(spec); spec.loader.exec_module(rc)
    books, nets = rc.own_books(); cf = rc.curves(); F = d.set_index("t"); cache = []
    for day, f in sorted(cf.items()):
        if day not in books or not any(a <= day < b for _, a, b in W): continue
        cap = 180.0 if day >= rc.R180 else 60.0; sc = 1.0 if cap == 180 else 1 / 3
        for pr in json.loads(Path(f).read_text())["products"]:
            t = pd.Timestamp(pr["delivery_start"]).tz_convert("UTC")
            if t not in F.index or not np.isfinite(F.loc[t].rt): continue
            pp = np.asarray(pr["price_eur_mwh"], float); S = np.asarray(pr["cumulative_supply_mw"], float); D = np.asarray(pr["cumulative_demand_mw"], float)
            live = books[day].get(t.hour, []); q_own = nets[day].get(t.hour, 0.0); rt = F.loc[t].rt
            Sb, Db = rc.strip(pp, S, D, live); q0, cp0 = rc.reclear(pp, Sb, Db, live)
            cache.append((day, t.hour, cap, sc, q_own, rt, pp, Sb, Db, live, q0 * (rt - 0.02 * (q0 - q_own) - cp0)))
    mkt = lambda q: [("buy", 1200.0, q)] if q > 0 else [("sell", -500.0, -q)]
    for n in NAMES:
        piv = d.pivot_table(index="day", columns="h", values=n).fillna(0); days = list(piv.index); pos = {x: i for i, x in enumerate(days)}
        def run(k):
            out = {}
            for day, h, cap, sc, q_own, rt, pp, Sb, Db, live, p0 in cache:
                leg = float(np.clip(q_own + sc * piv.loc[days[(pos[day] - k) % len(days)], h], -cap, cap) - q_own)
                if abs(leg) < 0.1: p = p0
                else: q, cp = rc.reclear(pp, Sb, Db, live + mkt(leg)); p = q * (rt - 0.02 * (q - q_own) - cp)
                out[day] = out.get(day, 0.0) + p - p0
            x = pd.Series(out); return x.mean() / x.std() * np.sqrt(len(x))
        real = run(0); pl = np.array([run(k) for k in range(5, 61, 3)])
        print(f"placebo {n}: real t{real:+.2f} (S26+S27 pooled) | share t>=real {(pl >= real).mean():.2f} | p50 {np.median(pl):+.2f} max {pl.max():+.2f}", flush=True)
