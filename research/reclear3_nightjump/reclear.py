"""Night-jump 40 -> 60 MW/z as an increment over the CURRENT master book, real DA-curve re-clear.

Master book (bot/strategy.py @ 624be24): v2rs selector with shape 2 MW/EUR, jump 80/40 (day/night MW/z), then
RHAT_UNIFIED_ALPHA 0.55: every product is executed as the R_hat convex MM ladder centred at R_hat + 0.55*q_live
(strategy_rhat_mm.decide_unified). RHAT_BLEND is False on master (reverted in 3b9cc6b), so the blend is only a side check.

q_live(day j, night n): day 06-23  q = 0.641*S + 2*shape14 + j*z*w(h); night 00-05  q = n*z; clip +-180.
Released curves (data/orders_decode + data/sf_shadow, to 2027-07-30), own logged book stripped (VM pnl.jsonl),
candidate re-added, all 24 h. PnL_h = q*(rt - k*(q - q_own) - cp).
Inputs: /tmp/rc3_nightjump/base.parquet (prep.py of /tmp/sf_r3x/fresh/h re-run on the 04:19 refresh, to 2027-08-05),
/tmp/sfrefit rd_*.json (forecasts, DA, settlement), /tmp/sf_r3x/fresh/pnl_vm.jsonl. No API calls.
  .venv/bin/python -I research/reclear3_nightjump/reclear.py > research/reclear3_nightjump/out_reclear.txt
"""
import importlib.util, json, subprocess
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path("/home/dev/projects/personal/second-foundation-quant")
OUT = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("rc", ROOT / "research/rhat_mm_verify/reclear.py")
rc = importlib.util.module_from_spec(spec); spec.loader.exec_module(rc)
src = subprocess.run(["git", "-C", str(ROOT), "show", "HEAD:bot/strategy_rhat_mm.py"], capture_output=True, text=True,
                     check=True).stdout
p = Path("/tmp/rc3_nightjump/dep_rmm.py"); p.write_text(src)
sp = importlib.util.spec_from_file_location("dep_rmm", p); rmm = importlib.util.module_from_spec(sp)
sp.loader.exec_module(rmm); rmm.ROOT = ROOT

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

_b = pd.read_parquet("/tmp/rc3_nightjump/base.parquet")
Q = pd.DataFrame(dict(day=_b.day.astype(str), h=_b.h.astype(int), s=_b.S.fillna(0.0), sh=_b.sh.fillna(0.0),
                      jz=_b.jz.fillna(0.0), w=_b.jw.fillna(0.0))).drop_duplicates(["day", "h"], keep="last") \
    .set_index(["day", "h"])


def own_books(path="/tmp/sf_r3x/fresh/pnl_vm.jsonl"):
    books, nets = {}, {}
    for line in open(path):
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
    return books, nets


books, nets = own_books(); cf = rc.curves()
CAP = 180.0


def mkt(q):
    return [] if abs(q) < 0.1 else [("buy", 1200.0, q)] if q > 0 else [("sell", -500.0, -q)]


def mm(center):
    return rmm.convex_mm_ladder(center, CAP, CAP, 10, rc.LO, rc.HI)


def scale(o, a):
    return [(sd, lim, v * a) for sd, lim, v in o if v * a >= 0.1]


def qlive(r, h, j, n):
    q = n * r.jz if h < 6 else 0.641 * r.s + 2.0 * r.sh + j * r.jz * r.w
    return float(np.clip(q, -CAP, CAP))


UNI = [(80, 40), (80, 60), (80, 80), (60, 40), (100, 40), (120, 40), (60, 60), (100, 60), (120, 60)]
CUR = [(80, 40), (80, 60), (60, 40), (120, 40)]
BL = [(120, 60), (120, 90), (80, 60), (80, 40)]

rows = []
for day, f in sorted(cf.items()):
    if day < rc.R180 or day not in books:
        continue
    for pr in json.loads(Path(f).read_text())["products"]:
        t = pd.Timestamp(pr["delivery_start"]).tz_convert("UTC"); h = t.hour
        if t not in F.index or (day, h) not in Q.index:
            continue
        r = F.loc[t]
        if not (np.isfinite(r.r_hat) and np.isfinite(r.rt)):
            continue
        qq = Q.loc[(day, h)]
        pp = np.asarray(pr["price_eur_mwh"], float)
        S = np.asarray(pr["cumulative_supply_mw"], float); D = np.asarray(pr["cumulative_demand_mw"], float)
        live = books[day].get(h, [])
        Sb, Db = rc.strip(pp, S, D, live)
        C = {"OWN": live}
        for j, n in UNI:
            C[f"U{j}/{n}"] = mm(r.r_hat + 0.55 * qlive(qq, h, j, n))
        for j, n in CUR:
            C[f"C{j}/{n}"] = mkt(qlive(qq, h, j, n))
        for j, n in BL:
            C[f"B{j}/{n}"] = scale(mkt(qlive(qq, h, j, n)), .5) + \
                scale(mm(r.r_hat + 60.0 * qq.jz * rmm.jump_weight(h)), .5)
        rec_ = dict(t=t, day=day, h=h, rt=r.rt, da=r.da, q_own=nets[day].get(h, 0.0), jz=qq.jz)
        for nm, o in C.items():
            q, cp = rc.reclear(pp, Sb, Db, o)
            rec_[nm + "|q"], rec_[nm + "|cp"] = q, cp
        rows.append(rec_)

R = pd.DataFrame(rows); R.to_parquet("/tmp/rc3_nightjump/rows.parquet")
print(f"rows {len(R)}, days {R.day.nunique()}, {R.day.min()}..{R.day.max()}; full-24h days "
      f"{int((R.groupby('day').size() == 24).sum())}")
own_ok = R[R.day >= "2027-04-05"]
print(f"sanity OWN re-clear vs logged fill (04-05..): corr {np.corrcoef(own_ok['OWN|q'], own_ok.q_own)[0, 1]:.4f}, "
      f"mean|d| {np.abs(own_ok['OWN|q'] - own_ok.q_own).mean():.3f} MW; cp vs DA mean|d| "
      f"{np.abs(own_ok['OWN|cp'] - own_ok.da).mean():.3f}")


def daily(nm, k, hours=None):
    x = R if hours is None else R[R.h.isin(hours)]
    q, cp = x[nm + "|q"], x[nm + "|cp"]
    return (q * (x.rt - k * (q - x.q_own) - cp)).groupby(x.day).sum()


def st(x):
    x = x.dropna()
    t = x.mean() / x.std(ddof=1) * np.sqrt(len(x)) if len(x) > 2 and x.std() > 0 else np.nan
    ex5 = x.drop(x.nlargest(5).index).mean()
    mo = x.groupby(pd.to_datetime(x.index).to_period("M")).mean()
    return dict(n=len(x), mean=x.mean(), t=t, ex5=ex5, worst=x.min(), mo=" ".join(f"{p.month:02d}:{v:+.0f}"
                                                                                       for p, v in mo.items()))


def fmt(s):
    return f"n{s['n']:3d} {s['mean']:+7.0f} t{s['t']:+5.2f} ex5 {s['ex5']:+7.0f} worst {s['worst']:+8.0f} | {s['mo']}"


W = [("R3 180 11-23..04-04 (pre)", rc.R180, "2027-04-05"), ("04-05..latest", "2027-04-05", "9999"),
     ("OOS 07-01..latest", "2027-07-01", "9999")]
summary = {}
for k in (0.02, 0.0087, 0.028):
    print(f"\n===== k={k}, all 24 h")
    for wl, a, b in W:
        sel = lambda x: x[(x.index >= a) & (x.index < b)]
        for base, cands in (("U80/40", [f"U{j}/{n}" for j, n in UNI if (j, n) != (80, 40)]),
                            ("C80/40", ["C80/60", "C60/40", "C120/40"]),
                            ("B120/60", ["B120/90", "B80/60", "B80/40"])):
            b0 = sel(daily(base, k))
            print(f"--- {wl} | base {base}: {fmt(st(b0))}")
            for c in cands:
                dlt = sel(daily(c, k)) - b0
                s_ = st(dlt); summary[(k, wl, c, base)] = s_
                print(f"    {c:8s} - {base}: {fmt(s_)}")
    print(f"  live master vs OWN (what traded) 04-05..: {fmt(st(daily('U80/40', k)[lambda v: v.index >= '2027-04-05'] - daily('OWN', k)[lambda v: v.index >= '2027-04-05']))}")

print("\n===== k=0.02, night step U80/60 - U80/40 by hour block (EUR/day), 04-05..latest")
for blk, hs in (("00-05", range(6)), ("06-11", range(6, 12)), ("12-23", range(12, 24))):
    x = daily("U80/60", 0.02, hs) - daily("U80/40", 0.02, hs)
    print(f"  {blk}: {fmt(st(x[x.index >= '2027-04-05']))}")
x = (daily("U80/60", 0.02) - daily("U80/40", 0.02))
x = x[x.index >= "2027-04-05"]
print("  5 best days:", x.nlargest(5).round(0).to_dict())
print("  5 worst days:", x.nsmallest(5).round(0).to_dict())
pd.to_pickle(summary, "/tmp/rc3_nightjump/summary.pkl")
