"""Skill vs luck for r3 (180 MW) leaders. Read-only on data/lead180_luck panels."""
import numpy as np, pandas as pd, pathlib, sys
ROOT = pathlib.Path(__file__).resolve().parents[2]
D = ROOT / "data/lead180_luck"
END = sys.argv[1] if len(sys.argv) > 1 else "2099"
t = pd.read_csv(D / "team_day.csv")
t = t[t.day <= END]
P = t.pivot_table(index="day", columns="team", values="pnl")
caps = t.groupby("day").cap.first()
LEAD = ["Shift Happens", "Mixstars", "Meow", "Pastikari", "qs595", "Lambda Mačka"]
R2L = ["Els Quantre Fantàstics", "fritezovane opice", "Gaians"]
US = "bahnaci.cz"
r3 = P[caps.reindex(P.index) == 180]
r2 = P[caps.reindex(P.index) == 60]
r1 = P[caps.reindex(P.index) == 20]
print(f"r3 days {len(r3)} ({r3.index[0]}..{r3.index[-1]}), r2 days {len(r2)}, r1 days {len(r1)}")

def stats(df):
    o = pd.DataFrame(index=df.columns)
    o["total_k"] = df.sum() / 1e3
    o["rank"] = o.total_k.rank(ascending=False).astype(int)
    o["mean"] = df.mean(); o["sd"] = df.std()
    o["t"] = o["mean"] / (o.sd / np.sqrt(len(df)))
    srt = np.sort(df.values, axis=0)[::-1]
    o["top5_k"] = srt[:5].sum(0) / 1e3
    o["ex5_k"] = srt[5:].sum(0) / 1e3
    o["ex10_k"] = srt[10:].sum(0) / 1e3
    o["exbot5_k"] = srt[:-5].sum(0) / 1e3
    # excess vs field median each day
    ex = df.sub(df.median(axis=1), axis=0)
    o["t_excess"] = ex.mean() / (ex.std() / np.sqrt(len(df)))
    return o.sort_values("total_k", ascending=False)

pd.set_option("display.width", 250, "display.max_columns", 30, "display.precision", 2)
S3 = stats(r3); S2 = stats(r2); S1 = stats(r1)
print("\n== r3 per-team concentration =="); print(S3)
print("\n== r2 (60 MW) per-team =="); print(S2[["total_k", "rank", "t", "t_excess", "ex5_k"]])
both = pd.DataFrame({"r1_t": S1.t_excess, "r2_t": S2.t_excess, "r3_t": S3.t_excess, "r2_rank": S2["rank"], "r3_rank": S3["rank"]}).sort_values("r3_rank")
print("\n== excess-t persistence across rounds =="); print(both)
print("spearman r2->r3 t_excess", both[["r2_t", "r3_t"]].corr("spearman").iloc[0, 1].round(3),
      " r1->r2", both[["r1_t", "r2_t"]].corr("spearman").iloc[0, 1].round(3),
      " r1->r3", both[["r1_t", "r3_t"]].corr("spearman").iloc[0, 1].round(3))

# monthly
m = r3.groupby(r3.index.str[:7]).sum() / 1e3
print("\n== r3 monthly k EUR (leaders, r2 leaders, us, field median) ==")
mm = m[LEAD + R2L + [US]].copy(); mm["median"] = m.median(axis=1); mm["ndays"] = r3.groupby(r3.index.str[:7]).size()
print(mm.T)
mr = m.rank(axis=1, ascending=False)
print("\nmonthly ranks"); print(mr[LEAD + R2L + [US]].T)
months = [c for c in m.index if (r3.index.str[:7] == c).sum() >= 25]
print("spearman of monthly team totals between full months:")
print(m.loc[months].T.corr("spearman").round(2))

# r2 monthly rank persistence for comparison
m2 = r2.groupby(r2.index.str[:7]).sum()
m2 = m2.loc[[c for c in m2.index if (r2.index.str[:7] == c).sum() >= 25]]
c2 = m2.T.corr("spearman").values
adj = [c2[i, i + 1] for i in range(len(c2) - 1)]
print(f"r2 adjacent-month spearman of team totals: mean {np.mean(adj):.2f} (n {len(adj)}), values {np.round(adj,2)}")

# correlations
print("\n== r3 daily correlation (leaders, us) ==")
print(r3[LEAD + R2L + [US]].corr().round(2))
fb = pd.read_csv(D / "days.csv").set_index("day").full_buy.reindex(r3.index)
print("\ncorr with full_buy (r3):"); print(r3.corrwith(fb).sort_values().round(2).to_string())
beta = r3.apply(lambda s: np.polyfit(fb, s, 1)[0])
print("\nbeta to full_buy by month (leaders, us, median):")
rows = {}
for mo in sorted(set(r3.index.str[:7])):
    idx = r3.index.str[:7] == mo
    rows[mo] = r3[idx].apply(lambda s: np.polyfit(fb[idx], s, 1)[0])
B = pd.DataFrame(rows)
print(B.loc[LEAD + R2L + [US]].round(2)); print("field median", B.median().round(2).to_dict())

# bootstrap rank stability (stationary block bootstrap, block 5 days)
rng = np.random.default_rng(7)
X = r3.values; n = len(X); teams = list(r3.columns)
NB = 4000; blk = 5
ranks = np.empty((NB, len(teams)))
for b in range(NB):
    idx = []
    while len(idx) < n:
        s = rng.integers(n); idx += [(s + k) % n for k in range(blk)]
    tot = X[idx[:n]].sum(0)
    ranks[b] = (-tot).argsort().argsort() + 1
R = pd.DataFrame(ranks, columns=teams)
bs = pd.DataFrame({"obs_rank": S3["rank"], "p_top4": (R <= 4).mean(), "p_top10": (R <= 10).mean(),
                   "rank_p05": R.quantile(0.05), "rank_p50": R.median(), "rank_p95": R.quantile(0.95)}).sort_values("obs_rank")
print("\n== block-bootstrap (5d) rank distribution r3 =="); print(bs)

# no-skill null: every team gets the cross-sectional mean (zero excess) but keeps its own excess noise
ex = r3.sub(r3.mean(1), axis=0)
sd = ex.std().values
obs_spread = r3.sum().max() - r3.sum().min()
obs_top = np.sort(r3.sum().values)[::-1]
# null A: sign-flip days of each team's excess independently -> keeps vol, kills mean; preserves heavy tails
NS = 4000; sims_top = np.empty((NS, len(teams))); sims_sd = np.empty(NS)
E = ex.values; base = r3.mean(1).values.sum()
for b in range(NS):
    sgn = rng.choice([-1, 1], size=E.shape)
    tot = base + (E * sgn).sum(0)
    sims_top[b] = np.sort(tot)[::-1]; sims_sd[b] = tot.std()
print("\n== no-skill null (sign-flip each team's daily excess) ==")
for k in [0, 1, 2, 3, 8, 20]:
    print(f"rank {k+1}: observed {obs_top[k]/1e3:8.0f}k   null p50 {np.median(sims_top[:,k])/1e3:8.0f}k  p95 {np.quantile(sims_top[:,k],0.95)/1e3:8.0f}k  P(null>=obs) {(sims_top[:,k]>=obs_top[k]).mean():.3f}")
print(f"cross-team sd of totals: observed {r3.sum().std()/1e3:.0f}k, null p50 {np.median(sims_sd)/1e3:.0f}k p95 {np.quantile(sims_sd,0.95)/1e3:.0f}k, P {(sims_sd>=r3.sum().std()).mean():.3f}")
# t-stat dispersion
te = (ex.mean() / (ex.std() / np.sqrt(n)))
print(f"var of excess t across teams: {te.var():.2f} (no-skill ~1, lower if correlated); n teams |t|>2: {(te.abs()>2).sum()} of {len(te)} (null exp {0.0455*len(te):.1f})")
print(te.sort_values().round(2).to_string())
# same for r2
ex2 = r2.sub(r2.mean(1), axis=0); te2 = ex2.mean() / (ex2.std() / np.sqrt(len(r2)))
print(f"r2: var excess t {te2.var():.2f}; |t|>2: {(te2.abs()>2).sum()} of {len(te2)}")
