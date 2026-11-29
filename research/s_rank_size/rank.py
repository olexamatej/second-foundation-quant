"""2028 linear proxy (K 0.0195) + GUARD placebo + rank bootstrap P(ahead of EQF after 150 d from -0.46M). PREREG.md.
Usage: .venv/bin/python -I rank.py"""
from pathlib import Path
import numpy as np, pandas as pd
O = Path(__file__).parent; K = 0.0195; THR = -34951.016939045505; GAP0 = -460e3; ND = 150; BLK = 5; NS = 20000
cols = ["delivery_utc", "market.spread_eur_mwh", "team.net_energy_mwh", "team.pnl_eur"]
H = pd.concat([pd.read_csv(f, usecols=cols) for f in ["/tmp/sfk/full_r3.csv", "/tmp/sfk/cmp/r3new.csv", "/tmp/sfk/cmp/r3live.csv"]])
H = H.drop_duplicates("delivery_utc", keep="last"); H["t"] = pd.to_datetime(H.delivery_utc, utc=True); H = H.sort_values("t")
H["day"] = H.t.dt.strftime("%Y-%m-%d"); H = H[H["market.spread_eur_mwh"].notna()]
s = H["market.spread_eur_mwh"].values; q0 = H["team.net_energy_mwh"].fillna(0).values
dp = H.groupby("day")["team.pnl_eur"].sum(min_count=20); dp = dp.reindex(pd.date_range(dp.index.min(), dp.index.max()).strftime("%Y-%m-%d"))


def inc_day(dq):
    return pd.Series(dq * s - K * dq * (q0 + dq), index=H.index).groupby(H.day.values).sum()


def guard_inc(shift=0):
    d2 = dp.shift(2 + shift) if shift == 0 else pd.Series(np.roll(dp.shift(2).values, shift), index=dp.index)
    trig = H.day.map(d2 <= THR).fillna(False).values.astype(bool)
    return inc_day(np.where(trig, -0.25 * q0, 0.0))


P = {"G125": inc_day(np.clip(1.25 * q0, -180, 180) - q0), "G150": inc_day(np.clip(1.5 * q0, -180, 180) - q0), "GUARD": guard_inc()}
ours = H.groupby("day")["team.pnl_eur"].sum()
ERAS = [("W26/27", "2026-12-01", "2027-04-01"), ("S27", "2027-05-01", "2027-10-01"), ("Oct27-Jan28", "2027-10-01", "2028-01-15"),
        ("2028-01-15..05-14", "2028-01-15", "2028-05-15")]
print("== 2028/180MW linear proxy K0.0195, Δ €/d (t) [base sd -> cfg sd]")
for n, x in P.items():
    out = []
    for lab, a, b in ERAS:
        m = (x.index >= a) & (x.index < b); v = x[m]; o = ours.reindex(v.index)
        out.append(f"{lab} n{m.sum()} {v.mean():+,.0f} (t{v.mean()/v.std()*np.sqrt(len(v)):+.2f}) sd {o.std()/1e3:.0f}k->{(o+v).std()/1e3:.0f}k")
    print(n, " | ".join(out))
# GUARD placebo: circular shifts of the trigger series, z over the 4 eras
def zg(x):
    ts = [x[(x.index >= a) & (x.index < b)] for _, a, b in ERAS[1:]]; return sum(v.mean() / v.std() * np.sqrt(len(v)) for v in ts) / np.sqrt(3)
real = zg(P["GUARD"]); pl = [zg(guard_inc(k)) for k in range(5, 60, 3)]
print(f"\nGUARD proxy z(3 eras ex W26/27, no triggers) real {real:+.2f}; placebo shifts {np.round(pl, 2).tolist()}; share >= real {np.mean(np.array(pl) >= real):.2f}")

# rank bootstrap
D4 = pd.read_csv("/tmp/sfk/cmp/daily4.csv", index_col=0) * 1e3; gap = (D4.us - D4.eqf).dropna()
print(f"\ndaily gap us-EQF {gap.index[0]}..{gap.index[-1]} n{len(gap)} mean {gap.mean()/1e3:+.1f}k sd {gap.std()/1e3:.1f}k corr(us,eqf) {D4.us.corr(D4.eqf):.2f}")
sc = pd.read_csv(O / "out_score.csv"); sc = sc[sc.k == 0.02].set_index("cfg")
rng = np.random.default_rng(0)
idx = rng.integers(0, len(gap) - BLK, size=(NS, ND // BLK))[:, :, None] + np.arange(BLK)
idx = idx.reshape(NS, -1)


def pahead(x):
    tot = GAP0 + x[idx].sum(1); return (tot > 0).mean(), np.percentile(tot, 50)


us = D4.us.reindex(gap.index); rows = []
for cfg in ["base", "G125", "G150", "GUARD_off", "L25", "L50"]:
    for edge in ("realised", "zero-mean"):
        g0 = gap - (gap.mean() if edge == "zero-mean" else 0)
        rec = dict(cfg=cfg, edge=edge)
        if cfg == "base":
            rec["P_proxy"], rec["med_proxy"] = pahead(g0.values); rec["P_S27cal"], rec["med_S27cal"] = rec["P_proxy"], rec["med_proxy"]
            rec["P_all180cal"] = rec["P_proxy"]
        else:
            key = "GUARD" if cfg == "GUARD_off" else cfg; sgn = -1 if cfg == "GUARD_off" else 1
            if key in P:
                inc = sgn * P[key].reindex(g0.index).fillna(0); rec["P_proxy"], rec["med_proxy"] = pahead((g0 + inc).values)
            for lab in ("S27", "all180"):
                r = sc.loc[key]; dmu = sgn * r[f"{lab}_d"]
                ratio = r[f"{lab}_sd_cfg"] / r[f"{lab}_sd_base"]; ratio = 1 / ratio if sgn < 0 else ratio
                x = g0 + dmu + (ratio - 1) * (us - us.mean())
                p, md = pahead(x.values); rec[f"P_{lab}cal"] = p
                if lab == "S27": rec["med_S27cal"] = md; rec["dmu_S27"] = dmu; rec["sdratio_S27"] = round(ratio, 3)
        rows.append(rec)
T = pd.DataFrame(rows); T.to_csv(O / "out_rank.csv", index=False)
pd.set_option("display.width", 250); print(T.round(3).to_string(index=False))
