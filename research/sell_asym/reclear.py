"""Asymmetric day-mean sizing (PREREG.md) as an increment over the master UNI55 book, on released DA curves.

Book CUR (task spec: RHAT_UNIFIED_ALPHA 0.55, shape 2 MW/EUR, jump 80/40): R_hat convex MM (module pinned at 86cfa43,
ladder 12..62) centred at r_hat + 0.55 * q_live, all 24 h. q_live = 40*jz (h<6) else 0.641*S + 2*sh + 80*jz*w, clip 180.
Candidates change q_live by its gate-known 24 h mean (qbar) asymmetrically, cap the buy side, or shift the centre.
Re-clear: released curves, our logged book stripped, candidate inserted; PnL/h = q*(rt - k*(q - q_own) - cp).
  .venv/bin/python -I research/sell_asym/reclear.py > research/sell_asym/out_reclear.txt
Inputs: /tmp/sfrefit/rd_*.json, /tmp/sf_asym/h/base.parquet (prep.py rebuilt), runs/live/pnl.jsonl + pnl_vm.jsonl,
data/{orders_decode,sf_shadow}/curves.
"""
import importlib.util, json, subprocess
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path("/home/dev/projects/personal/second-foundation-quant")
spec = importlib.util.spec_from_file_location("rc", ROOT / "research/rhat_mm_verify/reclear.py")
rc = importlib.util.module_from_spec(spec); spec.loader.exec_module(rc)
src = subprocess.run(["git", "-C", str(ROOT), "show", "86cfa43:bot/strategy_rhat_mm.py"], capture_output=True, text=True, check=True).stdout
p = Path("/tmp/sf_asym/rmm55.py"); p.write_text(src)
sp = importlib.util.spec_from_file_location("rmm55", p); rmm = importlib.util.module_from_spec(sp); sp.loader.exec_module(rmm); rmm.ROOT = ROOT

START, END = "2027-04-05", "2027-08-31"
df = rc.frame()
print("frame", df.delivery_utc.min(), "..", df.delivery_utc.max(), flush=True)
t_end = int(rc.core.training_arrays()["t"].max()) + 1
vm = rc.core.fitted(t_end, False, rc.v2.LAM)
rec = rc.v1.recent_spreads(df[["delivery_utc", "spread"]], df.delivery_utc.dt.floor("D"))
df = df.merge(rec, on="delivery_utc", how="left")
s, d = rc.core.predict(vm, df); df["r_v2"] = d + s
df["r_arch"] = rmm._pred_ridge(rmm._arch_model(), rmm._build_arch_features(df))
df["r_hat"] = 0.5 * (df.r_v2 + rc.causal_hour_bias(df, "rt", "r_v2")) + 0.5 * (df.r_arch + rc.causal_hour_bias(df, "rt", "r_arch"))
# DA of D-1 same hour (cleared at D-2 gate, known at D-1 12:00) for the R_hat-level candidates A9/A10
dap = df.assign(dd=pd.to_datetime(df.day)).pivot_table(index="dd", columns="hour", values="da").asfreq("D").shift(1)
dap = dap.stack().rename("da_prev").reset_index(); dap["day"] = dap.dd.dt.strftime("%Y-%m-%d")
df = df.merge(dap[["day", "hour", "da_prev"]], on=["day", "hour"], how="left")
F = df.set_index("delivery_utc")

_b = pd.read_parquet("/tmp/sf_asym/h/base.parquet")
Q = pd.DataFrame(dict(day=_b.day.astype(str), h=_b.h.astype(int), s=_b.S.fillna(0.0), sh=_b.sh.fillna(0.0),
                      jz=_b.jz.fillna(0.0), w=_b.jw.fillna(0.0))).drop_duplicates(["day", "h"], keep="last").set_index(["day", "h"])
Q["q"] = np.clip(np.where(Q.index.get_level_values("h") < 6, 40.0 * Q.jz, 0.641 * Q.s + 2.0 * Q.sh + 80.0 * Q.jz * Q.w), -180, 180)
QBAR = Q.q.groupby(level="day").mean()

books, nets = {}, {}
for line in [*open(ROOT / "runs/live/pnl.jsonl"), *open("/tmp/sf_r3x/fresh/pnl_vm.jsonl")]:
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


def lad(center, cb=180.0, bscale=1.0):
    o = rmm.convex_mm_ladder(center, cb, 180.0, 10, rc.LO, rc.HI)
    return [(s_, p_, v * bscale) if s_ == "buy" else (s_, p_, v) for s_, p_, v in o]


SHIFT = {"A1 LCAP20": lambda b: min(b, 20.0), "A2 LCAP0": lambda b: min(b, 0.0), "A3 LSH50": lambda b: 0.5 * b if b > 0 else b,
         "A4 SSH50": lambda b: 0.5 * b if b < 0 else b, "A5 SYM50": lambda b: 0.5 * b, "A8 SYMCAP20": lambda b: float(np.clip(b, -20, 20))}
# day-level centre excess e = 24 h mean(r_hat + 0.55 q - DA_{D-1}) (gate-known)
E = {}
for day, g in F.assign(q=[Q.q.get((d_, h_), np.nan) for d_, h_ in zip(F.day, F.hour)]).groupby("day"):
    E[day] = float(np.nanmean(g.r_hat + 0.55 * g.q - g.da_prev)) if g.da_prev.notna().any() else 0.0

rows, chk = [], []
for day, f in sorted(cf.items()):
    if day < START or day > END or day not in books or day not in QBAR.index:
        continue
    qb = float(QBAR[day]); e = E.get(day, 0.0)
    if not np.isfinite(e):
        e = 0.0
    for pr in json.loads(Path(f).read_text())["products"]:
        t = pd.Timestamp(pr["delivery_start"]).tz_convert("UTC"); h = t.hour
        if t not in F.index or (day, h) not in Q.index:
            continue
        r = F.loc[t]
        if not (np.isfinite(r.r_hat) and np.isfinite(r.rt)):
            continue
        pp = np.asarray(pr["price_eur_mwh"], float); S = np.asarray(pr["cumulative_supply_mw"], float)
        D = np.asarray(pr["cumulative_demand_mw"], float)
        live = books[day].get(h, [])
        Sb, Db = rc.strip(pp, S, D, live)
        q0 = float(Q.q[(day, h)])
        c0 = r.r_hat + 0.55 * q0
        C = {"CUR": lad(c0), "OWN": live}
        for n, fn in SHIFT.items():
            C[n] = lad(r.r_hat + 0.55 * float(np.clip(q0 - (qb - fn(qb)), -180, 180)))
        C["A6 BUYCAP90"] = lad(c0, cb=90.0)
        C["A7 BUY75"] = lad(c0, bscale=0.75)
        C["A9 RLSH50"] = lad(c0 - (0.5 * e if e > 0 else 0.0))
        C["A10 RLCAP10"] = lad(c0 - max(e - 10.0, 0.0))
        rec_ = dict(t=t, day=day, h=h, rt=r.rt, da=r.da, q_own=q_own if (q_own := nets[day].get(h, 0.0)) else 0.0, qbar=qb, e=e)
        for n, o in C.items():
            q, cp = rc.reclear(pp, Sb, Db, o)
            rec_[n + "|q"], rec_[n + "|cp"] = q, cp
        chk.append((abs(rec_["OWN|cp"] - r.da), abs(rec_["OWN|q"] - rec_["q_own"])))
        rows.append(rec_)

R = pd.DataFrame(rows); R.to_parquet("/tmp/sf_asym/reclear.parquet")
C_ = np.array(chk)
print(f"self-check OWN: hours {len(C_)}, |cp-DA|<0.01 {np.mean(C_[:, 0] < 0.01):.3f}, |q-q_own|<0.5 {np.mean(C_[:, 1] < 0.5):.3f}")
print(f"days {R.day.nunique()} ({R.day.min()}..{R.day.max()})")
NAMES = [c[:-2] for c in R.columns if c.endswith("|q") and c[:-2] not in ("CUR", "OWN")]


def daily(n, k):
    return (R[n + "|q"] * (R.rt - k * (R[n + "|q"] - R.q_own) - R[n + "|cp"])).groupby(R.day).sum()


def line(x):
    x = x.dropna()
    if len(x) < 3:
        return f"n{len(x)}"
    t = x.mean() / x.std(ddof=1) * np.sqrt(len(x))
    return f"n{len(x):3d} mean{x.mean():+7,.0f} t{t:+5.2f} ex5{x.sort_values().iloc[:-5].mean():+7,.0f} worst{x.min():+8,.0f}"


kz = pd.read_parquet("/tmp/sf_asym/kz_days.parquet").set_index("day").regime
W = [("04-05..07-30", "2027-04-05", "2027-07-31"), ("04-05..06-30", "2027-04-05", "2027-07-01"),
     ("OOS 07-01..07-30", "2027-07-01", "2027-07-31"), ("extra OOS 07-31..", "2027-07-31", "9999"), ("May-Jun", "2027-05-01", "2027-07-01")]
for k in (0.02, 0.0087, 0.028):
    print(f"\n===== k={k}, 24 h, Δ vs CUR (UNI55 book)")
    for wl, a, b in W:
        base = daily("CUR", k); base = base[(base.index >= a) & (base.index < b)]
        print(f"--- {wl}: CUR {line(base)}")
        for n in NAMES:
            x = daily(n, k); x = x[(x.index >= a) & (x.index < b)]
            print(f"   {n:12s} Δ {line(x - base)}")
    if k == 0.02:
        base = daily("CUR", k); rg = kz.reindex(base.index)
        print("\nby krejzac regime 04-05..07-30 (k 0.02): CUR " + " ".join(
            f"{g}:{base[(rg == g) & (base.index < '2027-07-31')].mean():+.0f}(n{((rg == g) & (base.index < '2027-07-31')).sum()})" for g in ("one_sided_sell", "one_sided_buy", "mixed")))
        for n in NAMES:
            x = daily(n, k) - base; x = x[x.index < "2027-07-31"]; rr = kz.reindex(x.index)
            print(f"   {n:12s} " + " ".join(f"{g}:{x[rr == g].mean():+.0f}" for g in ("one_sided_sell", "one_sided_buy", "mixed")))
