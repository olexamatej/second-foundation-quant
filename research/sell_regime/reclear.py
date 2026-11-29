"""Regime-state candidates as increments over the master book, real DA-curve re-clear (released curves, all 24 h).

Base = research/reclear3_nightjump U80/40: q_live day 06-23 = 0.641*S + 2*shape14 + 80*z*w(h), night 00-05 = 40*z,
clip +-180, executed as the R_hat convex MM ladder centred at R_hat + alpha*q_live (strategy_rhat_mm @ 1dc4ceb, the
validated unified-0.55 module; alpha 0.60 with the same ladder as a side check, see README for the 2a9c2b4 upgrade).
Candidate = same, with q_live modified on flagged days (A1/A2/A3 exactly as eval_proxy.py) before the ladder.
Own logged book (VM pnl.jsonl) stripped, candidate re-added. PnL_h = q*(rt - k*(q - q_own) - cp).
  .venv/bin/python -I research/sell_regime/reclear.py > research/sell_regime/out_reclear.txt
"""
import importlib.util, json, subprocess, sys
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path("/home/dev/projects/personal/second-foundation-quant")
TMP = Path("/tmp/sell_regime")
spec = importlib.util.spec_from_file_location("rc", ROOT / "research/rhat_mm_verify/reclear.py")
rc = importlib.util.module_from_spec(spec); spec.loader.exec_module(rc)
src = subprocess.run(["git", "-C", str(ROOT), "show", "1dc4ceb:bot/strategy_rhat_mm.py"], capture_output=True, text=True,
                     check=True).stdout
p = TMP / "dep_rmm.py"; p.write_text(src)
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

_b = pd.read_parquet(TMP / "base.parquet")
Q = pd.DataFrame(dict(day=_b.day.astype(str), h=_b.h.astype(int), s=_b.S.fillna(0.0), sh=_b.sh.fillna(0.0),
                      jz=_b.jz.fillna(0.0), w=_b.jw.fillna(0.0))).drop_duplicates(["day", "h"], keep="last") \
    .set_index(["day", "h"])
G = pd.read_parquet(TMP / "flags.parquet"); G.index = G.index.strftime("%Y-%m-%d")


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


def mm(center):
    return rmm.convex_mm_ladder(center, CAP, CAP, 10, rc.LO, rc.HI)


def qlive(r, h):
    return 40.0 * r.jz if h < 6 else 0.641 * r.s + 2.0 * r.sh + 80.0 * r.jz * r.w


def act(q, a, fs, fb):
    if a == "A1":
        q = 0.5 * q if (fs and q > 0) else q
    elif a == "A2":
        q = q - 20 if fs else q
    elif a == "A3":
        q = q + (-20 if fs and not fb else 0) + (20 if fb and not fs else 0)
    return float(np.clip(q, -CAP, CAP))


CANDS = [f"{s}-{a}" for s in ("S1", "S2", "S3") for a in ("A1", "A2", "A3")]   # S4 never flags in r3 (out_flags.txt)
rows = []
for day, f in sorted(cf.items()):
    if day < "2027-04-05" or day not in books or day not in G.index:
        continue
    g = G.loc[day]; lab = g.r
    for pr in json.loads(Path(f).read_text())["products"]:
        t = pd.Timestamp(pr["delivery_start"]).tz_convert("UTC"); h = t.hour
        if t not in F.index or (day, h) not in Q.index:
            continue
        r = F.loc[t]
        if not (np.isfinite(r.r_hat) and np.isfinite(r.rt)):
            continue
        q0 = qlive(Q.loc[(day, h)], h)
        pp = np.asarray(pr["price_eur_mwh"], float)
        S = np.asarray(pr["cumulative_supply_mw"], float); D = np.asarray(pr["cumulative_demand_mw"], float)
        live = books[day].get(h, [])
        Sb, Db = rc.strip(pp, S, D, live)
        C = {"OWN": live}
        for al in (0.55, 0.60):
            C[f"BASE@{al}"] = mm(r.r_hat + al * float(np.clip(q0, -CAP, CAP)))
            for c in CANDS:
                s_, a = c.split("-")
                C[f"{c}@{al}"] = mm(r.r_hat + al * act(q0, a, bool(g[f"{s_}_sell"]), bool(g[f"{s_}_buy"])))
            for a in ("A1", "A3"):
                C[f"ORACLE-{a}@{al}"] = mm(r.r_hat + al * act(q0, a, lab <= -0.8, lab >= 0.8))
        rec_ = dict(t=t, day=day, h=h, rt=r.rt, da=r.da, q_own=nets[day].get(h, 0.0), lab=lab)
        for nm, o in C.items():
            q, cp = rc.reclear(pp, Sb, Db, o)
            rec_[nm + "|q"], rec_[nm + "|cp"] = q, cp
        rows.append(rec_)

R = pd.DataFrame(rows); R.to_parquet(TMP / "rows.parquet")
full = R.groupby("day").size() == 24
R = R[R.day.isin(full[full].index)]
print(f"re-clear rows {len(R)}, full-24h days {R.day.nunique()}, {R.day.min()}..{R.day.max()}")
print(f"sanity OWN re-clear vs logged fill: corr {np.corrcoef(R['OWN|q'], R.q_own)[0, 1]:.4f}, "
      f"mean|d| {np.abs(R['OWN|q'] - R.q_own).mean():.3f} MW; cp vs DA mean|d| {np.abs(R['OWN|cp'] - R.da).mean():.3f}")


def daily(nm, k):
    q, cp = R[nm + "|q"], R[nm + "|cp"]
    return (q * (R.rt - k * (q - R.q_own) - cp)).groupby(R.day).sum()


def st(x):
    x = x.dropna()
    t = x.mean() / x.std(ddof=1) * np.sqrt(len(x)) if len(x) > 2 and x.std() > 0 else np.nan
    mo = x.groupby(pd.to_datetime(x.index).to_period("M")).mean()
    return dict(n=len(x), mean=x.mean(), t=t, ex5=x.drop(x.nlargest(5).index).mean(), worst=x.min(),
                mo=" ".join(f"{p.month:02d}:{v:+.0f}" for p, v in mo.items()))


def fmt(s):
    return f"n{s['n']:3d} {s['mean']:+7.0f} t{s['t']:+5.2f} ex5 {s['ex5']:+7.0f} worst {s['worst']:+8.0f} | {s['mo']}"


W = [("04-05..07-30 (scored live)", "2027-04-05", "2027-07-31"), ("  of which OOS 07-01..07-30", "2027-07-01", "2027-07-31"),
     ("fresh 07-31..latest", "2027-07-31", "9999")]
lab_d = R.groupby("day").lab.first()
summary = {}
for k in (0.02, 0.0087, 0.028):
    for al in ((0.55, 0.60) if k == 0.02 else (0.55,)):
        b0 = daily(f"BASE@{al}", k)
        print(f"\n===== k={k} alpha={al}")
        for wl, a, b in W:
            sel = lambda x: x[(x.index >= a) & (x.index < b)]
            print(f"--- {wl} | base: {fmt(st(sel(b0)))}")
            for c in CANDS + ["ORACLE-A1", "ORACLE-A3"]:
                dl = sel(daily(f"{c}@{al}", k) - b0)
                s_ = st(dl); summary[(k, al, wl.strip(), c)] = s_
                lb = lab_d.reindex(dl.index)
                print(f"    {c:10s} {fmt(s_)} | on sell days {dl[lb <= -0.8].mean():+.0f} buy {dl[lb >= 0.8].mean():+.0f}")
pd.to_pickle(summary, TMP / "reclear_summary.pkl")
