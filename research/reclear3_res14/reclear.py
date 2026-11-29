"""DA-curve re-clear of res14 / A28 / solar / solar+res14 as increments over the CURRENT master book.

Master book (bot/strategy.py on master, verified): RHAT_UNIFIED_ALPHA 0.55, RHAT_BLEND False, shape 2 MW/EUR,
jump 80/40 day/night, beta 0.025. Modelled as in research/mm_blend/h2h4.py ("UNI55"): R_hat convex MM ladder centred
at R_hat + 0.55 * q_live, q_live = clip(beta*S/0.039 + 2*sh + 80*z*w(h), +-180), night q_live = 40*z.

Candidate, deploy-like ("in"): the overlay is added to the hour tilt, i.e. q_live' = clip(q_live + dq), centre
R_hat + 0.55*q_live'. Also reported ("out"): the MM ladder unchanged plus a separate market-order leg dq
(the linear-proxy assumption that dq MW actually trade).

Released curves (data/orders_decode + data/sf_shadow, to 2027-07-30), our logged VM book stripped order by order
(/tmp/sf_r3x/fresh/pnl_vm.jsonl), candidate re-added, all 24 h. PnL/h = q (R - k (q - q_own) - cp); k 0.02 (+0.0087,
0.028). Q (pre-tilt S, shape, z) from prep.py rebuilt on the fresh r3.csv into /tmp/rc3_res14/base.parquet.
  .venv/bin/python -I research/reclear3_res14/reclear.py > research/reclear3_res14/out_reclear.txt
"""
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import signals  # noqa: E402

spec = importlib.util.spec_from_file_location("rc", ROOT / "research/rhat_mm_verify/reclear.py")
rc = importlib.util.module_from_spec(spec); spec.loader.exec_module(rc)
src = subprocess.run(["git", "-C", str(ROOT), "show", "HEAD:bot/strategy_rhat_mm.py"], capture_output=True, text=True,
                     check=True).stdout
p = Path("/tmp/rc3_res14/dep_rmm.py"); p.parent.mkdir(exist_ok=True); p.write_text(src)
sp = importlib.util.spec_from_file_location("dep_rmm", p); rmm = importlib.util.module_from_spec(sp)
sp.loader.exec_module(rmm); rmm.ROOT = ROOT

START = "2027-04-05"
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
print("frame", df.delivery_utc.min(), "..", df.delivery_utc.max(), flush=True)

_b = pd.read_parquet("/tmp/rc3_res14/base.parquet")
Q = pd.DataFrame(dict(day=_b.day.astype(str), h=_b.h.astype(int), s=_b.S.fillna(0.0), sh=_b.sh.fillna(0.0),
                      jz=_b.jz.fillna(0.0), w=_b.jw.fillna(0.0))).drop_duplicates(["day", "h"], keep="last").set_index(["day", "h"])
print("Q", Q.index[0], "..", Q.index[-1], flush=True)

P, _ = signals.panel()
O = signals.overlays(P)
DQ = {n: signals.long(O[n]) for n in ("res14", "A28", "solar", "solar+res14")}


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


def q_live(r, h):
    q = 40.0 * r.jz if h < 6 else 0.025 * r.s / 0.039 + 2.0 * r.sh + 80.0 * r.jz * r.w
    return float(np.clip(q, -CAP, CAP))


rows = []
for day, f in sorted(cf.items()):
    if day < START or day not in books:
        continue
    for pr in json.loads(Path(f).read_text())["products"]:
        t = pd.Timestamp(pr["delivery_start"]).tz_convert("UTC"); h = t.hour
        if t not in F.index or (day, h) not in Q.index:
            continue
        r = F.loc[t]
        if not np.isfinite(r.r_hat):
            continue
        pp = np.asarray(pr["price_eur_mwh"], float)
        Sb, Db = rc.strip(pp, np.asarray(pr["cumulative_supply_mw"], float), np.asarray(pr["cumulative_demand_mw"], float),
                          books[day].get(h, []))
        ql = q_live(Q.loc[(day, h)], h)
        C = {"BASE": mm(r.r_hat + 0.55 * ql), "OWN": books[day].get(h, [])}
        for n, s_ in DQ.items():
            dq = float(s_.get((day, h), 0.0))
            C[n + ".in"] = mm(r.r_hat + 0.55 * float(np.clip(ql + dq, -CAP, CAP)))
            C[n + ".out"] = C["BASE"] + mkt(dq)
        rec_ = dict(day=day, h=h, rt=r.rt, q_own=nets[day].get(h, 0.0))
        for n, o in C.items():
            q, cp = rc.reclear(pp, Sb, Db, o)
            rec_[n + "|q"], rec_[n + "|cp"] = q, cp
        rows.append(rec_)

R = pd.DataFrame(rows); R.to_parquet("/tmp/rc3_res14/reclear.parquet")
names = [c[:-2] for c in R.columns if c.endswith("|q")]
print("re-clear days", R.day.min(), "..", R.day.max(), "n", R.day.nunique(), flush=True)
# sanity: OWN re-clear reproduces our logged fills
print("OWN fill check: corr", round(float(np.corrcoef(R["OWN|q"], R.q_own)[0, 1]), 4),
      "mean|dq|", round(float((R["OWN|q"] - R.q_own).abs().mean()), 3))


def daily(n, k):
    q, cp = R[n + "|q"], R[n + "|cp"]
    return (q * (R.rt - k * (q - R.q_own) - cp)).groupby(R.day).sum()


def st(x):
    x = x.dropna()
    t = x.mean() / x.std(ddof=1) * np.sqrt(len(x))
    return dict(n=len(x), mean=round(x.mean()), t=round(t, 2), ex5=round(x.sort_values().iloc[:-5].mean()),
                worst=round(x.min()), worst_day=x.idxmin())


W = [("04-05..", START, "9999"), ("OOS 07-01..", "2027-07-01", "9999"), ("Apr", "2027-04-01", "2027-05-01"),
     ("May", "2027-05-01", "2027-06-01"), ("Jun", "2027-06-01", "2027-07-01"), ("Jul", "2027-07-01", "2027-08-01")]
out = []
for k in (0.02, 0.0087, 0.028):
    base = daily("BASE", k)
    for n in names:
        x = daily(n, k)
        for wl, a, b in W:
            m = (x.index >= a) & (x.index < b)
            out.append(dict(k=k, cand=n, window=wl, **{f"abs_{kk}": v for kk, v in st(x[m]).items() if kk in ("mean", "t")},
                            **st((x - base)[m])))
T = pd.DataFrame(out)
pd.set_option("display.width", 220); pd.set_option("display.max_rows", 500)
print("\nΔ vs BASE (master UNI55); abs_* = the variant's own level")
print(T.to_string(index=False))
T.to_csv(HERE / "out_reclear.csv", index=False)
# how many MW the overlay actually moves in the deploy-like path
for n in DQ:
    dqi = (R[n + ".in|q"] - R["BASE|q"]).abs().mean(); dqo = (R[n + ".out|q"] - R["BASE|q"]).abs().mean()
    print(f"{n}: mean |Δq| in {dqi:.1f} MW, out {dqo:.1f} MW; mean |dq| intended {DQ[n].loc[R.set_index(['day','h']).index.intersection(DQ[n].index)].abs().mean():.1f} MW")
