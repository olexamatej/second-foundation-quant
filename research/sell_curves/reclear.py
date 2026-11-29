"""Curve re-clear of the curve-feature candidates as increments over (an approximation of) the CURRENT master book.

Master (bot/strategy.py @ a1b2353): q_live day = clip(0.641*S + 2*shape14 + 80*z*w(h), +-180), night = clip(40*z, +-180);
executed as the unified R_hat convex MM (HEAD:bot/strategy_rhat_mm.py ladder, M 8..44) centred at
R_hat + 0.60*q_live + 25*z (00-05) / 12*z (18-23).  Approximations: R_hat bias = 14d causal hour bias (reclear3 tool), not
the new EWMA-5d bias; the load_f2 midnight jump (-6 EUR/z) is omitted (no 23h load log locally). Both are identical in
base and candidate, so only the interaction with the tilt is affected.
Candidates change q_live only: dq = -c*clip(x_{D-1}, -2, 2) (x = gate-legal curve feature z of D-1), or
SLOPE: alpha_eff = 0.60*(1 - 0.15*clip(sl100_z_{D-1}, -2, 2)) (less aggressive centre shift when D-1 merit order is steep).
Released curves (local files to 2027-09-05; window 04-05..07-30 primary, 07-31.. extra OOS), own logged VM book stripped, candidate re-added, all 24 h. pnl = q*(rt - k*(q-q_own) - cp).
Also: own DA impact per MW (cp with our book - cp stripped)/q_own vs D-1 and same-day curve slope.
  .venv/bin/python -I research/sell_curves/reclear.py > research/sell_curves/out_reclear.txt
"""
import importlib.util, json, subprocess, sys
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path("/home/dev/projects/personal/second-foundation-quant")
TMP = Path("/tmp/sell_curves")
spec = importlib.util.spec_from_file_location("rc", ROOT / "research/rhat_mm_verify/reclear.py")
rc = importlib.util.module_from_spec(spec); spec.loader.exec_module(rc)
src = subprocess.run(["git", "-C", str(ROOT), "show", "HEAD:bot/strategy_rhat_mm.py"], capture_output=True, text=True,
                     check=True).stdout
p = TMP / "dep_rmm.py"; p.write_text(src)
sp = importlib.util.spec_from_file_location("dep_rmm", p); rmm = importlib.util.module_from_spec(sp)
sp.loader.exec_module(rmm); rmm.ROOT = ROOT
print("ladder", rmm.VERSION, rmm.M_START, rmm.M_END, rmm.POWER)

df = rc.frame()
t_end = int(rc.core.training_arrays()["t"].max()) + 1
vm = rc.core.fitted(t_end, False, rc.v2.LAM)
rec = rc.v1.recent_spreads(df[["delivery_utc", "spread"]], df.delivery_utc.dt.floor("D"))
df = df.merge(rec, on="delivery_utc", how="left")
s, d = rc.core.predict(vm, df); df["r_v2"] = d + s
df["r_arch"] = rmm._pred_ridge(rmm._arch_model(), rmm._build_arch_features(df))
df["r_hat"] = (0.5 * (df.r_v2 + rc.causal_hour_bias(df, "rt", "r_v2"))
               + 0.5 * (df.r_arch + rc.causal_hour_bias(df, "rt", "r_arch")))
F = df.set_index("delivery_utc")

_b = pd.read_parquet(TMP / "base.parquet")
Q = pd.DataFrame(dict(day=_b.day.astype(str), h=_b.h.astype(int), s=_b.S.fillna(0.0), sh=_b.sh.fillna(0.0),
                      jz=_b.jz.fillna(0.0), w=_b.jw.fillna(0.0))).drop_duplicates(["day", "h"], keep="last") \
    .set_index(["day", "h"])
DD = pd.read_parquet(TMP / "days.parquet"); DD.index = pd.to_datetime(DD.index).strftime("%Y-%m-%d")
CH = pd.read_parquet(TMP / "curvehour.parquet").set_index("t")
books, nets = {}, {}
for line in open("/tmp/sf_r3x/fresh/pnl_vm.jsonl"):
    try:
        r = json.loads(line)
    except Exception:
        continue
    if r.get("voided_by"):
        continue
    b, n = {}, {}
    for x in r.get("hours") or []:
        h = int(x["hour"])
        b.setdefault(h, []).append((x["side"], float(x["price"]), float(x["mw"])))
        n[h] = n.get(h, 0.0) + (1 if x["side"] == "buy" else -1) * float(x.get("filled") or 0.0)
    books[r["day"]], nets[r["day"]] = b, n
cf = rc.curves()
CAP, ALPHA = 180.0, 0.60


def mm(center):
    return rmm.convex_mm_ladder(center, CAP, CAP, 10, rc.LO, rc.HI)


def qlive(r, h):
    q = 40.0 * r.jz if h < 6 else 0.641 * r.s + 2.0 * r.sh + 80.0 * r.jz * r.w
    return float(np.clip(q, -CAP, CAP))


def extra(r, h):
    return 25.0 * r.jz if h < 6 else 12.0 * r.jz if h >= 18 else 0.0


CANDS = {"C0d20": ("cheap0_d_z_l1", -1, 20, "day"), "C0d40": ("cheap0_d_z_l1", -1, 40, "day"),
         "C0a20": ("cheap0_d_z_l1", -1, 20, "all"), "C0ch20": ("cheap0_d_z_ch", -1, 20, "day"),
         "SL500d20": ("sl500_d_z_l1", +1, 20, "day")}
rows = []
for day, f in sorted(cf.items()):
    if day < "2027-04-05" or day not in books or day not in DD.index:
        continue
    drow = DD.loc[day]
    for pr in json.loads(Path(f).read_text())["products"]:
        t = pd.Timestamp(pr["delivery_start"]).tz_convert("UTC"); h = t.hour
        if t not in F.index or (day, h) not in Q.index:
            continue
        r = F.loc[t]
        if not (np.isfinite(r.r_hat) and np.isfinite(r.rt)):
            continue
        qq = Q.loc[(day, h)]
        pp = np.asarray(pr["price_eur_mwh"], float)
        S = np.asarray(pr["cumulative_supply_mw"], float); Dm = np.asarray(pr["cumulative_demand_mw"], float)
        live = books[day].get(h, [])
        Sb, Db = rc.strip(pp, S, Dm, live)
        ql, ex = qlive(qq, h), extra(qq, h)
        C = {"OWN": live, "NONE": [], "U": mm(r.r_hat + ALPHA * ql + ex)}
        for nm, (col, sg, c, hrs) in CANDS.items():
            x = drow[col]
            dq = 0.0 if not np.isfinite(x) or (hrs == "day" and h < 6) else sg * c * float(np.clip(x, -2, 2))
            C[nm] = mm(r.r_hat + ALPHA * float(np.clip(ql + dq, -CAP, CAP)) + ex)
        xs = drow["sl100_d_z_l1"]
        a_eff = ALPHA * (1 - 0.15 * float(np.clip(xs, -2, 2))) if np.isfinite(xs) else ALPHA
        C["SLOPE"] = mm(r.r_hat + a_eff * ql + ex)
        rec_ = dict(t=t, day=day, h=h, rt=r.rt, da=r.da, q_own=nets[day].get(h, 0.0),
                    sl100_same=CH.sl100.get(t, np.nan), sl100_l1=drow["sl100_d_l1"], sl100_z_l1=xs,
                    sell=bool(drow["sell"]))
        for nm, o in C.items():
            q, cp = rc.reclear(pp, Sb, Db, o)
            rec_[nm + "|q"], rec_[nm + "|cp"] = q, cp
        rows.append(rec_)

R = pd.DataFrame(rows); R.to_parquet(TMP / "rows.parquet")
print(f"rows {len(R)}, days {R.day.nunique()}, {R.day.min()}..{R.day.max()}; full-24h days "
      f"{int((R.groupby('day').size() == 24).sum())}")
print(f"sanity OWN re-clear vs logged fill: corr {np.corrcoef(R['OWN|q'], R.q_own)[0, 1]:.4f}, mean|d| "
      f"{np.abs(R['OWN|q'] - R.q_own).mean():.3f} MW; cp vs DA mean|d| {np.abs(R['OWN|cp'] - R.da).mean():.3f}")


def daily(nm, k):
    q, cp = R[nm + "|q"], R[nm + "|cp"]
    return (q * (R.rt - k * (q - R.q_own) - cp)).groupby(R.day).sum()


def st(x):
    x = x.dropna()
    t = x.mean() / x.std(ddof=1) * np.sqrt(len(x)) if len(x) > 2 and x.std() > 0 else np.nan
    mo = x.groupby(pd.to_datetime(x.index).to_period("M")).mean()
    return (f"n{len(x):3d} {x.mean():+7.0f} t{t:+5.2f} ex5 {x.drop(x.nlargest(5).index).mean():+7.0f} worst {x.min():+8.0f}"
            f" | " + " ".join(f"{p.month:02d}:{v:+.0f}" for p, v in mo.items()))


sellday = R.groupby("day").sell.first()
W = [("04-05..07-30", "2027-04-05", "2027-07-31"), ("04-05..06-30", "2027-04-05", "2027-07-01"),
     ("May-Jun", "2027-05-01", "2027-07-01"), ("OOS 07-01..07-30", "2027-07-01", "2027-07-31"),
     ("extra OOS 07-31..latest", "2027-07-31", "9999"), ("ALL 04-05..latest", "2027-04-05", "9999")]
for k in (0.02, 0.0087, 0.028):
    print(f"\n===== k={k}")
    b0 = daily("U", k)
    for wl, a, b in W[:1] + W[3:]:
        sel = lambda v: v[(v.index >= a) & (v.index < b)]
        print(f"  {wl:24s} master U abs: {st(sel(b0))}\n  {wl:24s} master U - OWN: {st(sel(b0 - daily('OWN', k)))}")
    for nm in list(CANDS) + ["SLOPE"]:
        dlt = daily(nm, k) - b0
        print(f"--- {nm} - U")
        for wl, a, b in W:
            x = dlt[(dlt.index >= a) & (dlt.index < b)]
            sv = x[sellday.reindex(x.index).values]
            print(f"    {wl:30s} {st(x)} | SELL n{len(sv)} {sv.mean():+.0f}")

# own impact vs curve slope
x = R[(R.q_own.abs() > 5)].copy()
x["imp"] = (x["OWN|cp"] - x["NONE|cp"]) / x.q_own * 100       # EUR/MWh per 100 MW of our net
print("\nOwn DA impact per 100 MW of our net fill (hours |q_own|>5):", f"median {x.imp.median():.2f}, mean {x.imp.mean():.2f}")
for c in ("sl100_same", "sl100_l1", "sl100_z_l1"):
    ok = x[[c, "imp"]].replace([np.inf, -np.inf], np.nan).dropna()
    print(f"  corr(imp, {c}) {ok.imp.corr(ok[c]):+.3f} spearman {ok.imp.corr(ok[c], method='spearman'):+.3f} n{len(ok)}")
dd = x.groupby("day").agg(imp=("imp", "median"), s1=("sl100_l1", "first"), s0=("sl100_same", "mean"))
print(f"  daily: corr(median imp, D-1 slope) {dd.imp.corr(dd.s1, method='spearman'):+.3f}, "
      f"corr(median imp, same-day slope) {dd.imp.corr(dd.s0, method='spearman'):+.3f}, n{len(dd)}")
