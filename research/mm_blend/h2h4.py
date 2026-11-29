"""Head-to-head on released curves: current live book vs R_hat MM (deployed cabdcde params) vs blends. All 24 h.
Reuses research/rhat_mm_verify/reclear.py (frame, strip, reclear, own_books, curves, stats)."""
import importlib.util, json, subprocess, sys
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path("/home/dev/projects/personal/second-foundation-quant")
spec = importlib.util.spec_from_file_location("rc", ROOT / "research/rhat_mm_verify/reclear.py")
rc = importlib.util.module_from_spec(spec); spec.loader.exec_module(rc)

src = subprocess.run(["git", "-C", str(ROOT), "show", "origin/master:bot/strategy_rhat_mm.py"], capture_output=True, text=True, check=True).stdout
p = Path("/tmp/rhv/dep_rmm.py"); p.parent.mkdir(exist_ok=True); p.write_text(src)
sp = importlib.util.spec_from_file_location("dep_rmm", p); rmm = importlib.util.module_from_spec(sp); sp.loader.exec_module(rmm); rmm.ROOT = ROOT

df = rc.frame()
t_end = int(rc.core.training_arrays()["t"].max()) + 1
vm = rc.core.fitted(t_end, False, rc.v2.LAM)
rec = rc.v1.recent_spreads(df[["delivery_utc", "spread"]], df.delivery_utc.dt.floor("D"))
df = df.merge(rec, on="delivery_utc", how="left")
s, d = rc.core.predict(vm, df); df["r_v2"] = d + s
df["r_arch"] = rmm._pred_ridge(rmm._arch_model(), rmm._build_arch_features(df))
df["r_hat"] = 0.5 * (df.r_v2 + rc.causal_hour_bias(df, "rt", "r_v2")) + 0.5 * (df.r_arch + rc.causal_hour_bias(df, "rt", "r_arch"))
F = df.set_index("delivery_utc")

_b = pd.read_parquet("/tmp/sf_r3x/fresh/h/base.parquet")
Q = pd.DataFrame(dict(day=_b.day.astype(str), h=_b.h.astype(int), s=_b.S.fillna(0.0), sh=_b.sh.fillna(0.0),
                      jz=_b.jz.fillna(0.0), w=_b.jw.fillna(0.0))).drop_duplicates(["day", "h"], keep="last").set_index(["day", "h"])
_old = pd.read_parquet("/tmp/sf_lufy/curq.parquet").set_index(["day", "h"])
_j = _old.join(Q, rsuffix="_n", how="inner")
print("Q check vs curq:", len(_j), {c: round(float(np.corrcoef(_j[c], _j[c + "_n"])[0, 1]), 4) for c in ("s", "sh", "jz")}, flush=True)
def _own_books(path="/tmp/sf_r3x/fresh/pnl_vm.jsonl"):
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
rc.own_books = _own_books
books, nets = rc.own_books(); cf = rc.curves()
MKT_B, MKT_S = 1200.0, -500.0

def mkt(q):
    return [] if abs(q) < 0.1 else [("buy", MKT_B, q)] if q > 0 else [("sell", MKT_S, -q)]

def mm(center, cap):
    return rmm.convex_mm_ladder(center, cap, cap, 10, rc.LO, rc.HI)

def scale(o, a):
    return [(sd, lim, v * a) for sd, lim, v in o if v * a >= 0.1]

def cur_q(day, h, cap, jump=60.0, njump=30.0, shape=2.0, beta=0.025):
    r = Q.loc[(day, h)]
    if h < 6:
        q = njump * r.jz
    else:
        q = beta * r.s / 0.039 + shape * r.sh + jump * r.jz * r.w
    return float(np.clip(q, -cap, cap)), float(r.jz)

rows = []
for day, f in sorted(cf.items()):
    if day < "2026-01-01" or day not in books:
        continue
    prods = json.loads(Path(f).read_text())["products"]
    cap = 180.0 if day >= rc.R180 else 60.0
    for pr in prods:
        t = pd.Timestamp(pr["delivery_start"]).tz_convert("UTC"); h = t.hour
        if t not in F.index or (day, h) not in Q.index:
            continue
        r = F.loc[t]
        if not np.isfinite(r.r_hat):
            continue
        pp = np.asarray(pr["price_eur_mwh"], float); S = np.asarray(pr["cumulative_supply_mw"], float); D = np.asarray(pr["cumulative_demand_mw"], float)
        live = books[day].get(h, [])
        Sb, Db = rc.strip(pp, S, D, live)
        q_own = nets[day].get(h, 0.0)
        qc, jz = cur_q(day, h, cap)
        rj = r.r_hat + 25.0 * jz * rmm.jump_weight(h)
        def cq(j, n):
            return mkt(cur_q(day, h, cap, jump=j, njump=n)[0])
        def mmj(e, c=cap):
            return mm(r.r_hat + e * jz * rmm.jump_weight(h), c)
        q80 = cur_q(day, h, cap, jump=80, njump=40)[0]
        C = {
            "CUR": mkt(q80),
            "UNI55": mm(r.r_hat + 0.55 * q80, cap),
            "UNI100": mm(r.r_hat + 1.00 * q80, cap),
            "OWN": live,
            "BL_c120_mJ60": scale(cq(120, 60), .5) + scale(mmj(60), .5),
        }
        C_unused = {
            "CUR80": cq(80, 40), "CUR100": cq(100, 50), "CUR120": cq(120, 60),
            "MMJ40": mmj(40), "MMJ60": mmj(60),
            "BL_c100_mJ40": scale(cq(100, 50), .5) + scale(mmj(40), .5),
            "BL_c120_mJ60": scale(cq(120, 60), .5) + scale(mmj(60), .5),
        }
        rec_ = dict(t=t, day=day, h=h, rt=r.rt, da=r.da, q_own=q_own)
        for n, o in C.items():
            q, cp = rc.reclear(pp, Sb, Db, o)
            rec_[n + "|q"], rec_[n + "|cp"] = q, cp
        rows.append(rec_)

R = pd.DataFrame(rows); R.to_parquet("/tmp/sf_lufy/h2h4.parquet")
names = [c[:-2] for c in R.columns if c.endswith("|q")]

def daily(n, k, hours=None):
    x = R if hours is None else R[R.h.isin(hours)]
    q, cp = x[n + "|q"], x[n + "|cp"]
    return (q * (x.rt - k * (q - x.q_own) - cp)).groupby(x.day).sum()

W = [("180 NEW 04-05..", "2027-04-05", "9999"), ("180 Apr", "2027-04-01", "2027-05-01"), ("180 May", "2027-05-01", "2027-06-01"), ("180 Jun", "2027-06-01", "2027-07-01"), ("180 02-15..04-04", "2027-02-15", "2027-04-05"), ("180 ..02-14", rc.R180, "2027-02-15"), ("180 all", rc.R180, "9999"), ("180 H1", rc.R180, "2027-01-04"), ("180 H2", "2027-01-04", "9999"), 
     ("60 2026H1", "2026-01-01", "2026-07-01"), ("60 2026H2", "2026-07-01", rc.R180), ("60 2026", "2026-01-01", rc.R180)]
for k in (0.0087, 0.02, 0.028):
    if k != 0.02: print('(k', k, 'below)')
    print(f"\n===== k={k}  24h, Δ vs CUR")
    for wl, a, b in W:
        base = daily("CUR", k); base = base[(base.index >= a) & (base.index < b)]
        print(f"--- {wl}: CUR {rc.stats(base)}")
        for n in names[1:]:
            x = daily(n, k); x = x[(x.index >= a) & (x.index < b)]
            print(f"   {n:9s} {rc.stats(x)} | Δ {rc.stats(x - base)}")
print("\n===== k=0.02 by hour block, 180 MW, mean/day")
for n in names:
    print(n, {blk: round(daily(n, 0.02, hs)[lambda v: v.index >= rc.R180].mean()) for blk, hs in
              (("00-05", range(6)), ("06-11", range(6, 12)), ("12-17", range(12, 18)), ("18-23", range(18, 24)))})
