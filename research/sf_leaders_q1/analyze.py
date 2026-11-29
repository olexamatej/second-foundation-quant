"""What do the leaders do that we don't? Per-window leader PnL vs ours vs regime, and which gate-known factor their PnL
"mimics" (implied side). Periods: P1 = 2025-07-31..10-29 (daily, delivery days, teams.json), P2 = 2025-11-01..latest
(top-5 blocks from leaderboard.jsonl + all-team noon windows from poller snapshots).

Factor legs (hourly, gate-known): leg_f(h) = 60·S_h·z(f_h), z standardised over the live year. A team that is long when f is
high earns Σ leg_f, so corr(team PnL, Σ leg_f) > 0 says "trades with f". Also sign legs: full_buy, our sign, am1 sign.
Usage: analyze.py > out_analyze.txt
"""
import numpy as np, pandas as pd
import sys, pathlib; sys.path.insert(0, str(pathlib.Path(__file__).parent))
from q1data import (LEAD, US, blocks, features, proxy_q, shat, snaps_daily, spreads, teams_daily, window_key)

pd.set_option("display.width", 250); pd.set_option("display.max_columns", 40)
S = spreads().spread
SH, X = shat()
F = features()
ix = S.index.intersection(SH.index).intersection(F.index)
full = ix.floor("D").value_counts(); ix = ix[ix.floor("D").isin(full[full == 24].index)].sort_values()
s, sh, f = S[ix], SH[ix], F.loc[ix]
q = proxy_q(sh.to_numpy())
z = lambda v: (v - np.nanmean(v)) / np.nanstd(v)
LEGS = {
    "full_buy": 60 * s,
    "us_proxy": pd.Series(q * s - 0.02 * q * q, index=ix),
    "us_sign60": 60 * np.sign(sh) * s,
    "off_sign60": 60 * np.sign(X.off.reindex(ix)) * s,          # Ŝ_v2, overlay off
    "am1_sign": 60 * np.sign(f.am1) * s,
    "d2_sign": 60 * np.sign(f.d2) * s,
    "sh2_sign": 60 * np.sign(f.sh2) * s,
    "hbias": 60 * s * np.where(f.hour.between(6, 16), 1, np.where(f.hour >= 20, -1, 0)),
    "weekend_long": 60 * s * np.where(f.dow >= 5, 1, -1),
}
for c in ("netload_z", "load_z", "wind_z", "solar_z", "da_lvl_z", "da_dev", "am1", "d2", "sh2", "disp_wind", "disp_load",
          "thermal"):
    LEGS["z_" + c] = 60 * s * np.nan_to_num(z(f[c].to_numpy().astype(float)))
L = pd.DataFrame(LEGS)


def legs_by(noon):
    return L.groupby(window_key(L.index, noon)).sum()


LD, LN = legs_by(False), legs_by(True)
TD = teams_daily()
SD = snaps_daily()
names = list(LEAD) + [US]
ab = {**LEAD, US: "us"}


def corr_table(P, Lw, lab):
    P = P[[c for c in names if c in P]].rename(columns=ab)
    P = P.join(Lw, how="inner")
    if len(P) < 5: return
    P["lead_avg"] = P[[ab[t] for t in LEAD if ab[t] in P]].mean(axis=1)
    P["gap"] = P.lead_avg - P.us
    cols = [ab[t] for t in LEAD if ab[t] in P] + ["us", "lead_avg", "gap"]
    C = pd.DataFrame({c: [P[c].corr(P[l]) for l in Lw.columns] for c in cols}, index=Lw.columns)
    print(f"\n[{lab}] n={len(P)} {P.index.min()}..{P.index.max()}  mean/day k: " +
          ", ".join(f"{c} {P[c].mean() / 1e3:.1f}" for c in cols))
    print("corr(team window PnL, factor leg):"); print(C.round(2).to_string())
    return P


print("live hours", len(ix), ix.min(), ix.max())
P1 = corr_table(TD.loc["2025-07-31":"2025-10-29"], LD, "P1 daily 07-31..10-29 (delivery day)")
P0 = corr_table(TD.loc["2025-01-01":"2025-07-30"], LD, "P0 daily 01-01..07-30 (delivery day, 20 MW)")
P2d = corr_table(SD.loc["2025-11-01":], LN, "P2 daily noon windows (poller)")

# blocks (top-5 present at both ends) P2
B = blocks()
rows = []
for b in B:
    w = [x for x in b["wins"] if x in LN.index]
    if len(w) < len(b["wins"]) or not w: continue
    r = {"a": b["a"], "b": b["b"], "n": len(w)} | {ab[t]: b.get(t, np.nan) for t in names} | LN.loc[w].sum().to_dict()
    rows.append(r)
BK = pd.DataFrame(rows)
BK.to_csv(__import__("pathlib").Path(__file__).with_name("blocks.csv"), index=False)
print(f"\n[P2 blocks] n_blocks={len(BK)} days={BK.n.sum()} ({BK.a.min()}..{BK.b.max()})")
lead = [ab[t] for t in LEAD]
BK["lead_avg"] = BK[lead].mean(axis=1)
BK["gap"] = BK.lead_avg - BK.us
per = lambda c: (BK[c] / BK.n)
print("per-day mean k (block-weighted), non-NaN blocks:",
      {c: round(BK[c].sum() / BK.n[BK[c].notna()].sum() / 1e3, 2) for c in lead + ["us", "lead_avg", "gap"]})
C = pd.DataFrame({c: [per(c).corr(per(l)) for l in L.columns] for c in lead + ["us", "lead_avg", "gap"]}, index=L.columns)
print("corr(per-day block PnL, per-day factor leg):"); print(C.round(2).to_string())

# regime splits in P2 blocks: by sign of full_buy in block, weekend share
BK["fb_sign"] = np.sign(BK.full_buy)
print("\nP2 blocks by sign of block full_buy (k EUR/day):")
g = BK.groupby("fb_sign")
print(pd.DataFrame({c: g[c].sum() / g.n.sum() / 1e3 for c in lead + ["us", "lead_avg", "gap", "full_buy", "us_proxy"]}).round(2).to_string())
print("\nP2 blocks per row (k EUR):")
print(BK[["a", "b", "n"] + lead + ["us", "us_proxy", "full_buy", "hbias", "am1_sign", "z_netload_z", "z_wind_z"]].assign(
    **{c: (lambda c: BK[c] / 1e3)(c) for c in lead + ["us", "us_proxy", "full_buy", "hbias", "am1_sign", "z_netload_z", "z_wind_z"]}).round(0).to_string(index=False))

# P1 day-level regime splits (leaders vs us), comparison period
for lab, P in (("P1", P1), ("P2 daily", P2d)):
    if P is None: continue
    P = P.copy(); P["fb_sign"] = np.sign(P.full_buy)
    print(f"\n{lab} by full_buy sign (k/day):")
    print(P.groupby("fb_sign")[[ab[t] for t in LEAD if ab[t] in P] + ["us", "us_proxy", "gap", "full_buy"]].mean().div(1e3).round(2).to_string())
    wk = pd.to_datetime(P.index).day_of_week >= 5
    print(f"{lab} weekend vs weekday gap k/day: wkday {P.gap[~wk].mean() / 1e3:.2f} (n {(~wk).sum()}), wkend {P.gap[wk].mean() / 1e3:.2f} (n {wk.sum()})")
    # implied full-size day side on one-sided days: leader pnl / full_buy (≈ net fraction long)
    one = P.full_buy.abs() > P.full_buy.abs().median()
    imp = P.loc[one, [ab[t] for t in LEAD if ab[t] in P] + ["us"]].div(P.loc[one, "full_buy"], axis=0)
    print(f"{lab} implied net long fraction (pnl/full_buy) on large-|fb| days, mean | sign-agree-with-us:")
    print(pd.DataFrame({"mean": imp.mean(), "abs": imp.abs().mean(), "agree_us": [(np.sign(imp[c]) == np.sign(imp.us)).mean() for c in imp]}).round(2).to_string())
