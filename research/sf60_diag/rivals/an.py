"""Rivals at 60 MW: per-day PnL stats, correlation with us, conditional on our bad days,
exposure to full-sell / hourly-bias benchmarks, and a joint-bootstrap projection of the
remaining 60 + 180 MW rounds (what we need for top 3, mean vs variance).

Input: data/teams_all.json  (GET dashboard/api/agent/v1/teams?days=all, see fetch.sh)
Run:   python3 -I research/sf60_diag/rivals/an.py [path]
"""
import json
import sys
from pathlib import Path

import numpy as np

P = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent / "data/teams_all.json"
d = json.load(open(P))
names = {t["team_id"]: t["team_name"] for t in d["teams"]}
us = d["our_team"]["team_id"]
tot = {t["team_id"]: t["overall_pnl_eur"] for t in d["teams"]}
rows = [x for x in d["daily"] if str(x.get("complete")) in ("True", "true", "1") or x.get("complete") is True]
r60 = [x for x in rows if float(x["cap_mw"]) == 60]
r20 = [x for x in rows if float(x["cap_mw"]) == 20]
ids = list(names)


def mat(rs):
    return np.array([[float(x["published_pnl_eur"].get(i, 0.0) or 0.0) for i in ids] for x in rs])


M60, M20 = mat(r60), mat(r20)
U = ids.index(us)
fs = np.array([float(x["full_sell_eur"]) for x in r60])
hb = np.array([float(x["hourly_bias_eur"]) for x in r60])
orc = np.array([float(x["oracle_eur"]) for x in r60])
print(f"as of {rows[-1]['day']}: 60MW days {len(r60)} ({r60[0]['day']}..{r60[-1]['day']}), 20MW days {len(r20)}")
order = sorted(range(len(ids)), key=lambda j: -tot[ids[j]])
u = M60[:, U]
bad = u < np.percentile(u, 33)
print(f"our bad days (bottom third, n={bad.sum()}): our mean {u[bad].mean():,.0f}")
print("\nteam                       total_k  60MW mean   sd    hit  corr_us  beta_us  bad-day mean  win-on-bad  "
      "beta_fullsell beta_hbias  sd60/sd20 mean60/mean20 oracle%")
for j in order[:10]:
    x = M60[:, j]
    x20 = M20[:, j]
    A = np.c_[np.ones_like(fs), fs, hb]
    b = np.linalg.lstsq(A, x, rcond=None)[0]
    c = np.corrcoef(x, u)[0, 1] if j != U else 1.0
    beta = np.cov(x, u)[0, 1] / u.var(ddof=1)
    print(f"{names[ids[j]][:26]:26s} {tot[ids[j]]/1e3:7.0f} {x.mean():9,.0f} {x.std(ddof=1):6,.0f} {np.mean(x>0):5.2f}"
          f" {c:7.2f} {beta:8.2f} {x[bad].mean():12,.0f} {np.mean(x[bad]>u[bad]):10.2f}"
          f" {b[1]:12.3f} {b[2]:9.3f} {x.std(ddof=1)/x20.std(ddof=1):9.2f} {x.mean()/x20.mean():11.2f}"
          f" {100*x.sum()/orc.sum():6.1f}")

print("\nper-day 60MW (k EUR): day regime full_sell | us | top5")
top = [j for j in order if j != U][:5]
print("day        regime          fs_k   us  " + " ".join(f"{names[ids[j]][:7]:>7s}" for j in top))
for i, x in enumerate(r60):
    print(f"{x['day']} {x['regime']:15s} {fs[i]/1e3:6.1f} {u[i]/1e3:5.1f} " +
          " ".join(f"{M60[i, j]/1e3:7.1f}" for j in top))

# what the leaders' gain over us comes from
print("\ncumulative 60MW gap (rival - us), split by regime, k EUR")
regs = np.array([x["regime"] for x in r60])
for j in top:
    g = M60[:, j] - u
    print(f"{names[ids[j]][:26]:26s} total {g.sum()/1e3:7.0f} | " +
          " ".join(f"{k}:{g[regs==k].sum()/1e3:6.0f}" for k in ("one_sided_buy", "one_sided_sell", "mixed")))

# ---- projection: remaining rounds ----
# Raw bootstrap would compound the 35-day regime means (rivals ~10k/day) into nonsense, so:
# equal-skill null = every top-10 team's 60MW days are demeaned to the top-10 cross-team mean
# (keeps each team's vol and the joint correlation, removes skill), then our edge is shifted.
N_ROUNDS_60, N_ROUNDS_180 = 480, 720
rem60 = N_ROUNDS_60 - len(r60)
rng = np.random.default_rng(0)
S = 20000
T10 = order[:10]
cur = np.array([tot[ids[j]] for j in T10])
X = M60[:, T10]
X = X - X.mean(0) + X.mean()  # equal skill
UU = T10.index(U)
gaps = sorted(cur - cur[UU])[::-1]
eq = rem60 + 3 * N_ROUNDS_180
dsd = np.std(M60[:, order[2]] - u, ddof=1)
print(f"\nprojection: {rem60} more 60MW + {N_ROUNDS_180} 180MW rounds = {eq} 60MW-equivalent days (linear x3)")
print(f" gap to #3 now {gaps[2]/1e3:.0f}k -> needs +{gaps[2]/eq:.0f} EUR/60MW-day = +{3*gaps[2]/eq:.0f} EUR/180MW-day over #3"
      f" (sd of daily us-vs-#3 diff at 60MW = {dsd:,.0f}; total-diff sd ~{dsd*np.sqrt(rem60+9*N_ROUNDS_180)/1e6:.1f}M)")
print(f" observed 60MW us-minus-#3 drift {np.mean(u-M60[:, order[2]]):,.0f}/day -> x3 at 180 = "
      f"{3*np.mean(u-M60[:, order[2]])*N_ROUNDS_180/1e6:.1f}M over the phase if it persists")


def sim(our_shift60=0.0, our_scale=3.0, rival_scale=3.0):
    i60 = rng.integers(0, len(r60), (S, rem60))
    i180 = rng.integers(0, len(r60), (S, N_ROUNDS_180))
    b60, b180 = X[i60].sum(1), X[i180].sum(1)
    fin = cur + b60 + rival_scale * b180
    m = X[:, UU].mean()
    fin[:, UU] = (cur[UU] + b60[:, UU] + our_shift60 * rem60
                  + our_scale * (b180[:, UU] - N_ROUNDS_180 * m) + our_scale * N_ROUNDS_180 * m
                  + 3 * our_shift60 * N_ROUNDS_180)
    rank = (fin > fin[:, [UU]]).sum(1) + 1
    return rank


print(" equal-skill null, our edge shift per 60MW-day (x3 at 180):")
for sh in (-6000, -3000, -1000, 0, 1000, 3000):
    rank = sim(sh)
    print(f"   shift {sh:+6d}: P(top3) {np.mean(rank<=3):.3f} P(top1) {np.mean(rank==1):.3f}")
print(" variance vs mean at fixed per-MW edge (our 180MW size vs rivals' x3):")
for sh in (-3000, 0):
    for os_ in (2.0, 3.0):
        rank = sim(sh, os_)
        print(f"   shift {sh:+6d} our_scale {os_}: P(top3) {np.mean(rank<=3):.3f} P(top1) {np.mean(rank==1):.3f}")
