"""Score PREREG configs (re-clear) + placebo for GUARD + 2028 proxy + rank bootstrap. Usage: .venv/bin/python -I score.py"""
from pathlib import Path
import numpy as np, pandas as pd
O = Path(__file__).parent
R = pd.read_parquet(O / "reclear.parquet")
rt = pd.read_parquet("/home/dev/projects/personal/second-foundation-quant/research/s_c2_reclear/reclear.parquet")[["day", "h", "rt"]]
R = R.merge(rt, on=["day", "h"], how="left"); R = R[R.rt.notna()]
N = ["G125", "G150", "GUARD", "L25", "L50"]
W = [("S26", "2026-05-06", "2026-10-01"), ("S27", "2027-05-01", "2027-10-01"), ("all180", "2026-11-23", "2027-12-20")]


def daily(n, k, D=R):
    q, cp = D[n + "|q"], D[n + "|cp"]; return (q * (D.rt - k * (q - D.q_own) - cp)).groupby(D.day).sum()


def st(x):
    x = x.dropna(); return x.mean(), x.mean() / x.std() * np.sqrt(len(x)), x.sort_values().iloc[:-5].mean(), len(x)


rows = []
for k in (0.02, 0.028):
    base = daily("OWN", k)
    for n in N:
        y = daily(n, k); x = y - base; rec = dict(k=k, cfg=n); ts = []
        for lab, a, b in W:
            m = (x.index >= a) & (x.index < b)
            mu, t, ex5, nn = st(x[m]); ts += [t] if lab != "all180" else []
            rec.update({f"{lab}_d": round(mu), f"{lab}_t": round(t, 2), f"{lab}_ex5": round(ex5), f"{lab}_sd_base": round(base[m].std()),
                        f"{lab}_sd_cfg": round(y[m].std()), f"{lab}_n": nn})
        rec["z"] = round(sum(ts) / np.sqrt(2), 2); rows.append(rec)
S = pd.DataFrame(rows); S.to_csv(O / "out_score.csv", index=False)
pd.set_option("display.width", 250); print(S.to_string(index=False))

# trigger stats + placebo for GUARD (circular shift of the D-2 pnl series): need increments recomputed -> linear in factor:
# GUARD q = 0.75 q_own when triggered; reuse the G-type idea: re-clear exact for real trigger only; placebo uses proxy from the
# exact per-day Δ of a 0.75 scale on every day = Δ_all(day) (approx: GUARD Δ on trigger days == Δ of scaling on that day).
G = R.assign(trig=R["GUARD|leg"].abs() > 0.1)
td = G.groupby("day").trig.any()
print("\nGUARD trigger days:", {lab: int(td[(td.index >= a) & (td.index < b)].sum()) for lab, a, b in W},
      "of", {lab: int(((td.index >= a) & (td.index < b)).sum()) for lab, a, b in W})
