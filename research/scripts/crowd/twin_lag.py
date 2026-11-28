"""Follow-up to twin.py: is others' flow at D aligned with OUR side at D−2 (copy of released curves) or with D−2 spread?"""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
sys.argv = [sys.argv[0]]
HERE = Path(__file__).parent
exec(open(HERE / "twin.py").read().split("v2 = ours")[0])  # reuse loading: ours, oth (own steps removed)
lh = pd.read_csv(C / "live_hours.csv", parse_dates=["delivery_start"])
lh["day"] = lh.delivery_start.dt.strftime("%Y-%m-%d"); lh["h"] = lh.delivery_start.dt.hour
sp = lh.set_index(["day", "h"]).spread
capb = lh.set_index(["day", "h"]).buy_cap_est
on = oth.groupby(["day", "h", "sgn"]).mw.sum().unstack(fill_value=0); on = (on[1] - on[-1]).rename("lim")
us = ours.set_index(["day", "h"]).sgn
def shift(s, k):
    i = s.index.to_frame(index=False); i["day"] = (pd.to_datetime(i.day) + pd.Timedelta(days=k)).dt.strftime("%Y-%m-%d")
    return pd.Series(s.values, index=pd.MultiIndex.from_frame(i))
J = pd.concat([on, capb.rename("cap"), us.rename("us0"), shift(us, 1).rename("us1"), shift(us, 2).rename("us2"),
               shift(np.sign(sp), 2).rename("sp2"), shift(sp, 2).rename("sp2v")], axis=1).dropna()
J["hh"] = J.index.get_level_values(1)
D = J.drop(columns="hh") - J.groupby("hh").transform("mean")
print("n", len(J)); print("within-hour corr matrix:\n", D.corr().round(2).to_string())
for y in ("lim", "cap"):
    A = np.c_[np.ones(len(D)), D[["us2", "sp2", "us0"]].values]; b, *_ = np.linalg.lstsq(A, D[y].values, rcond=None)
    e = D[y].values - A @ b; se = np.sqrt(np.diag(np.linalg.inv(A.T @ A)) * (e @ e) / (len(e) - 4))
    print(f"{y} ~ us2 + sign(spread D−2) + us0: coef {np.round(b[1:], 1)} se {np.round(se[1:], 1)}")
# exact copy: other order at D with price == our price at D−2 same hour (±0.01) and same side
o2 = ours.assign(day=(pd.to_datetime(ours.day) + pd.Timedelta(days=2)).dt.strftime("%Y-%m-%d"))
x = oth.merge(o2[["day", "h", "side", "price", "mw"]], on=["day", "h", "side"], suffixes=("", "_us2"))
for tol in (0.01, 1.0):
    print(f"other orders at D priced within ±{tol} of our D−2 order (same side, hour):", int((np.abs(x.price - x.price_us2) <= tol).sum()), "of", len(o2))
# per-day sign agreement of each 20 MW step with us2 -> any single 'shadow' step size?
a = oth.merge(o2[["day", "h", "sgn"]].rename(columns={"sgn": "us2"}), on=["day", "h"])
print("share of other team steps on our D−2 side:", round((a.sgn == a.us2).mean(), 3), "| by step size:")
a["sz"] = pd.cut(a.mw, [0, 1.5, 10, 19.99, 20.01, 1e9])
print(a.groupby("sz", observed=True).apply(lambda t: pd.Series({"n": len(t), "same_share": (t.sgn == t.us2).mean().round(3)})).to_string())

print("\nwithin-hour coef of others' net MW on our D−2 sign, by step size bucket (controls: sign spread D−2, us0):")
for lo, hi in [(0, 1.5), (1.5, 19.99), (19.99, 20.01), (20.01, 1e9)]:
    s = oth[(oth.mw > lo) & (oth.mw <= hi)].groupby(["day", "h", "sgn"]).mw.sum().unstack(fill_value=0)
    s = (s.get(1, 0) - s.get(-1, 0)).reindex(J.index, fill_value=0.0)
    y = s - s.groupby(J.hh).transform("mean")
    A = np.c_[np.ones(len(D)), D[["us2", "sp2", "us0"]].values]; b, *_ = np.linalg.lstsq(A, y.values, rcond=None)
    e = y.values - A @ b; se = np.sqrt(np.diag(np.linalg.inv(A.T @ A)) * (e @ e) / (len(e) - 4))
    print(f"  ({lo},{hi}] MW: us2 {b[1]:+.1f} ± {se[1]:.1f}, us0 {b[3]:+.1f} ± {se[3]:.1f}")
# filled vs submitted: use fills at live DA? (orders file has no fill flag) -> by-day stability of us2 coefficient
print("\nby-day halves:")
days = sorted(set(J.index.get_level_values(0)))
for part in (days[: len(days) // 2], days[len(days) // 2:]):
    k = J.index.get_level_values(0).isin(part); Dk = D[k]
    A = np.c_[np.ones(k.sum()), Dk[["us2", "sp2", "us0"]].values]; b, *_ = np.linalg.lstsq(A, Dk.lim.values, rcond=None)
    print(f"  {part[0]}..{part[-1]}: us2 coef {b[1]:+.1f} MW")

print("\nv2-only (D−2 and D both v2, full 24 h books):")
v2days = set(ours[ours.strat == "v2"].day)
k = np.array([(d in v2days) and ((pd.Timestamp(d) - pd.Timedelta(days=2)).strftime("%Y-%m-%d") in v2days) for d in J.index.get_level_values(0)])
for name, src in [("all limit", oth), (">20 MW steps", oth[oth.mw > 20.01]), ("<=20 MW steps", oth[oth.mw <= 20.01])]:
    s = src.groupby(["day", "h", "sgn"]).mw.sum().unstack(fill_value=0)
    s = (s.get(1, 0) - s.get(-1, 0)).reindex(J.index, fill_value=0.0)
    Jk = J[k].assign(y=s[k]); Dk = Jk.drop(columns="hh") - Jk.groupby("hh").transform("mean")
    A = np.c_[np.ones(len(Dk)), Dk[["us2", "us1", "us0", "sp2"]].values]; b, *_ = np.linalg.lstsq(A, Dk.y.values, rcond=None)
    e = Dk.y.values - A @ b; se = np.sqrt(np.diag(np.linalg.inv(A.T @ A)) * (e @ e) / (len(e) - 5))
    print(f"  {name:14s} n={len(Dk)}: us2 {b[1]:+.1f}±{se[1]:.1f}  us1 {b[2]:+.1f}±{se[2]:.1f}  us0 {b[3]:+.1f}±{se[3]:.1f}  sign sp2 {b[4]:+.1f}±{se[4]:.1f}")
# same with total others (incl. cap bucket) from live_hours
lh2 = lh.set_index(["day", "h"]); tot = (lh2.team_net - lh2.own_net).reindex(J.index)
Jk = J[k].assign(y=tot[k]); Dk = Jk.drop(columns="hh") - Jk.groupby("hh").transform("mean")
A = np.c_[np.ones(len(Dk)), Dk[["us2", "us1", "us0", "sp2"]].values]; b, *_ = np.linalg.lstsq(A, Dk.y.values, rcond=None)
e = Dk.y.values - A @ b; se = np.sqrt(np.diag(np.linalg.inv(A.T @ A)) * (e @ e) / (len(e) - 5))
print(f"  total others   n={len(Dk)}: us2 {b[1]:+.1f}±{se[1]:.1f}  us1 {b[2]:+.1f}±{se[2]:.1f}  us0 {b[3]:+.1f}±{se[3]:.1f}  sign sp2 {b[4]:+.1f}±{se[4]:.1f}")

big = oth[oth.mw > 20.01].copy()
print("\n>20 MW steps:", len(big), "by side", big.side.value_counts().to_dict())
print(big.price.round(0).value_counts().head(12).to_string())
print("mw quantiles", big.mw.quantile([.1, .5, .9]).round(1).to_dict())
b2 = big.merge(o2[["day", "h", "sgn"]].rename(columns={"sgn": "us2"}), on=["day", "h"])
print("price class vs our D−2 side agreement:")
b2["cls"] = np.select([b2.price <= -499.9, b2.price < -89.85, b2.price > 1199], ["floor -500", "< -90", "cap"], "inside")
print(b2.groupby("cls").apply(lambda t: pd.Series({"n": len(t), "mw": t.mw.mean().round(1), "same": (t.sgn == t.us2).mean().round(2)})).to_string())

print("\nclean sources, day-clustered se (v2 days):")
art = (oth.mw > 20.01) & (oth.price > -89.85)  # thermal steps misread as team sells
srcs = {"<=20 MW team steps": oth[oth.mw <= 20.01], "limit excl. thermal artefacts": oth[~art]}
lh2 = lh.set_index(["day", "h"])
for name, src in srcs.items():
    s = src.groupby(["day", "h", "sgn"]).mw.sum().unstack(fill_value=0)
    s = (s.get(1, 0) - s.get(-1, 0)).reindex(J.index, fill_value=0.0)
    for nm, yv in [(name, s), (name + " + cap est", s + capb.reindex(J.index))]:
        Jk = J[k].assign(y=yv[k]); Dk = Jk.drop(columns="hh") - Jk.groupby("hh").transform("mean")
        X = Dk[["us0", "us1", "us2", "sp2"]].values; A = np.c_[np.ones(len(Dk)), X]
        b, *_ = np.linalg.lstsq(A, Dk.y.values, rcond=None); e = Dk.y.values - A @ b
        XtXi = np.linalg.inv(A.T @ A); dd = Jk.index.get_level_values(0).values
        meat = sum(np.outer(A[dd == q].T @ e[dd == q], A[dd == q].T @ e[dd == q]) for q in np.unique(dd))
        G = len(np.unique(dd)); se = np.sqrt(np.diag(XtXi @ meat @ XtXi) * G / (G - 1))
        print(f"  {nm:42s} G={G}: us0 {b[1]:+.1f}±{se[1]:.1f}  us1 {b[2]:+.1f}±{se[2]:.1f}  us2 {b[3]:+.1f}±{se[3]:.1f}  sp2 {b[4]:+.1f}±{se[4]:.1f}")
