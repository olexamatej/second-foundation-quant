"""E2 step 3: paired daily Δ stats from /tmp/r4_E2/reclear_hourly.pkl. NW HAC t (L 4), ex-top-5, share Δ>0, month signs."""
import numpy as np, pandas as pd
R = pd.read_pickle("/tmp/r4_E2/reclear_hourly.pkl")
ARMS = ["A1_LIN", "A2_EVE", "A3_EVECLIP", "A4_SGN"]


def nw_t(x, L=4):
    x = np.asarray(x, float); n = len(x); u = x - x.mean()
    v = u @ u / n + 2 * sum((1 - l / (L + 1)) * (u[l:] @ u[:-l]) / n for l in range(1, L + 1))
    return x.mean() / np.sqrt(v / n)


cols = [c for c in R.columns if c.count("_") >= 1 and not c.endswith(("_fill", "_q")) and c.split("_")[0] in ("cap60", "b180")]
D = R.groupby("day")[cols].sum()
for sz in ("cap60", "b180"):
    for lab, W in (("TUNE 07-31..04-25", D[D.index <= "2026-04-25"]), ("HOLDOUT 04-26..", D[D.index >= "2026-04-26"])):
        print(f"\n[{sz}] {lab}: n {len(W)} days {W.index.min()}..{W.index.max()}  BASE {W[f'{sz}_BASE'].mean():,.0f}/d")
        for a in ARMS:
            x = W[f"{sz}_{a}"] - W[f"{sz}_BASE"]
            mo = x.groupby(x.index.str[:7]).sum()
            print(f"  {a:11s} Δ {x.mean():+8,.0f}/d  HAC t {nw_t(x):+.2f}  tot {x.sum():+,.0f}  ex5 {x.sort_values().iloc[:-5].sum():+,.0f}"
                  f"  Δ>0 {(x > 0).mean():.2f} (≠0 {(x != 0).mean():.2f})  months {''.join('+' if v > 0 else '-' for v in mo)}")
    Hh = R.copy()
    for a in ARMS:
        Hh["d"] = Hh[f"{sz}_{a}"] - Hh[f"{sz}_BASE"]
        b = pd.cut(Hh.hour, [5, 9, 15, 19, 23], labels=["06-09", "10-15", "16-19", "20-23"])
        g = Hh.groupby([Hh.day >= "2026-04-26", b], observed=True).d.sum() / Hh.groupby(Hh.day >= "2026-04-26").day.nunique()
        print(f"  [{sz}] {a} by block €/d (False=tune, True=holdout): " + ", ".join(f"{k[0]!s:.1}{k[1]} {v:+.0f}" for k, v in g.items()))
        fr = {nm: (Hh[f"{sz}_{nm}_fill"].sum() / Hh[f"{sz}_{nm}_q"].sum()) for nm in ("BASE", a)}
        print(f"     fill rate BASE {fr['BASE']:.3f} → {fr[a]:.3f}")
