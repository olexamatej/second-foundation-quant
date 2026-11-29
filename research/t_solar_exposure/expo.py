"""Task 1+2+4: where the midday position comes from, and how much PnL variance is midday solar error."""
import json, numpy as np, pandas as pd
d = pd.read_parquet("/tmp/sfk_solar_frame.parquet")
K2 = 2 * 0.0195; B = 0.025
# --- live log decomposition (shat_final is post-tilt) ---
rows = [json.loads(l) for l in open("../../runs/live/shat_final.jsonl")]
L = []
for r in rows:
    nm = r["strategy"]; sm = 2.0 if "shape14x2" in nm else 0.0
    jd = float(nm.split("-jump")[1].split("-")[0]) if "-jump" in nm else 0.0
    for p, s in zip(r["products"], r["s_hat"]):
        t = pd.Timestamp(p); L.append((r["day"], t.hour, s, sm, jd))
L = pd.DataFrame(L, columns=["day", "h", "s_post", "sm", "jd"]).drop_duplicates(["day", "h"], keep="last")
x = L.merge(d, on=["day", "h"], how="inner")
x["shapeMW"] = x.sm * x.sh14.fillna(0); x["jumpMW"] = x.jd * x.jz * x.jw
x["tiltMW"] = x.shapeMW + x.jumpMW
x["shatMW"] = B * x.s_post / K2 - x.tiltMW          # pre-tilt S_hat leg in MW
x["tgt"] = np.clip(B * x.s_post / K2, -x.cap, x.cap)
x["exec"] = x.q0 - x.tgt                           # rhatu execution / ladder fill residual
mid = x[x.h.between(8, 15)]
pd.set_option("display.width", 220)
print("=== midday (08-15) mean MW by leg, per month (live log days) ===")
g = mid.groupby("m")[["q0", "tgt", "shatMW", "shapeMW", "jumpMW", "exec"]].mean().round(1)
g["n_d"] = mid.groupby("m").day.nunique(); print(g.to_string())
print("\n=== correlation of daily-mean midday leg with daily-mean midday solar error se (GW) ===")
dm = mid.groupby("day").agg(m=("m", "first"), se=("se", "mean"), s=("s", "mean"), q0=("q0", "mean"),
                            shat=("shatMW", "mean"), shape=("shapeMW", "mean"), jump=("jumpMW", "mean"), ex=("exec", "mean"))
for c in ["q0", "shat", "shape", "jump", "ex"]:
    print(f"{c:6s} all {dm[c].corr(dm.se):+.2f}  2028-02 {dm[dm.m=='2028-02'][c].corr(dm[dm.m=='2028-02'].se):+.2f}  | corr w/ spread {dm[c].corr(dm.s):+.2f}")
# per-leg midday PnL contribution (approx q_leg * spread)
print("\n=== midday PnL by leg ~ sum_h leg*spread, k EUR/day ===")
for c, col in [("q0", "q0"), ("shat", "shatMW"), ("shape", "shapeMW"), ("jump", "jumpMW"), ("exec", "exec")]:
    v = (mid[col] * mid.s).groupby(mid.day).sum(); mm = mid.groupby("day").m.first()
    print(f"{c:6s} all {v.mean()/1e3:+6.1f}  by month " + " ".join(f"{k[2:]}:{a/1e3:+.1f}" for k, a in v.groupby(mm).mean().items()))
# --- Task 2: variance attributable to midday solar error ---
print("\n=== Task 2: Var of solar part of midday PnL, by month (all R2+R3 days) ===")
M = d[d.h.between(8, 15) & d.s.notna()].copy()
out = []
for m, y in M.groupby("m"):
    X = np.c_[np.ones(len(y)), y.se.fillna(0)]; b = np.linalg.lstsq(X, y.s, rcond=None)[0][1]
    sol = (y.q0 * b * y.se.fillna(0)).groupby(y.day).sum()
    midp = (y.q0 * y.s).groupby(y.day).sum()
    tot = d[(d.m == m)].groupby("day").pnl.sum()
    fixed = (y.q0 * -17 * y.se.fillna(0)).groupby(y.day).sum()
    out.append((m, round(b, 1), round(y.q0.mean()), round(sol.mean()/1e3, 1), round(sol.std()/1e3, 1), round(fixed.std()/1e3, 1),
                round(midp.std()/1e3, 1), round(tot.std()/1e3, 1), round(sol.var()/tot.var(), 2), round(sol.var()/midp.var(), 2),
                round(midp.mean()/1e3, 1), round(tot.mean()/1e3, 1)))
T = pd.DataFrame(out, columns=["m", "b_sol", "midq", "solPnL_k", "sd_sol_k", "sd_-17se_k", "sd_mid_k", "sd_tot_k",
                               "share_tot", "share_mid", "midPnL_k", "totPnL_k"])
print(T.to_string(index=False))
T.to_csv("task2_by_month.csv", index=False)
