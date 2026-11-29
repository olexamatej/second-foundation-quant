"""Round 2 curve re-clear of the PREREG_R2 grid over the master HEAD book (bot/strategy_rhat_mm.py ew5-nel-8-44 at
2a9c2b4 = HEAD, alpha 0.60, ladder 8..44, EWMA 5d/21d hour bias, +25/+12 EUR/z night/evening wind, -6 EUR/z load_f2 jump).
Book N: R_hat convex MM ladder centred at r_hat_n + 0.60*q_live + extras, all 24 h, cap 180.
Day-mean variants B1-B7: q_live' = clip(q_live - Delta_c(day), +-180) (Delta from r2_proxy.py, gate-legal).
Ladder-price variants: B8 buy limits -4, B9 sell limits +4, B10 = B8 on qbar > 0 days.
Released curves (data/orders_decode + data/sf_shadow, to 2027-09-21), own logged book (VM pnl_vm.jsonl copy, to 09-21)
stripped, candidate inserted. pnl_h = q*(rt - k*(q - q_own) - cp). No API calls.
  .venv/bin/python -I research/sell_asym/r2_reclear.py > research/sell_asym/out_r2_reclear.txt
"""
import importlib.util, json, subprocess
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path("/home/dev/projects/personal/second-foundation-quant")
TMP = Path("/tmp/sell_asym2")
spec = importlib.util.spec_from_file_location("rc", ROOT / "research/rhat_mm_verify/reclear.py")
rc = importlib.util.module_from_spec(spec); spec.loader.exec_module(rc)
src = subprocess.run(["git", "-C", str(ROOT), "show", "HEAD:bot/strategy_rhat_mm.py"], capture_output=True, text=True,
                     check=True).stdout
p = TMP / "rmm_head.py"; p.write_text(src)
sp = importlib.util.spec_from_file_location("rmm_head", p); rN = importlib.util.module_from_spec(sp)
sp.loader.exec_module(rN); rN.ROOT = ROOT
assert rN.VERSION == "ew5-nel-8-44" and (rN.M_START, rN.M_END) == (8.0, 44.0)


def ew_hour_bias(df, tgt_col, pred_col, days=21, hl=5.0, prior=2.0):
    """Same as research/sell_anatomy/reclear.py (strategy_rhat_mm @ 2a9c2b4 _causal_r_bias)."""
    t = df.delivery_utc.dt.tz_convert(None).to_numpy()
    tgt, pred, hr = df[tgt_col].to_numpy(float), df[pred_col].to_numpy(float), df.hour.to_numpy()
    out = np.full(len(df), np.nan)
    for d, idx in df.groupby("day").indices.items():
        gate = (pd.Timestamp(d) - pd.Timedelta(hours=12)).to_datetime64()
        m = (t + np.timedelta64(1, "h") <= gate) & (t >= gate - np.timedelta64(days, "D")) & np.isfinite(tgt) & np.isfinite(pred)
        if m.sum() < 72:
            continue
        res = tgt[m] - pred[m]
        w = 0.5 ** (((gate - t[m]) / np.timedelta64(1, "s")) / 86400.0 / hl)
        gm = (w * res).sum() / w.sum()
        if abs(gm) > 100:
            continue
        for i in idx:
            mh = hr[m] == hr[i]
            b = ((w[mh] * res[mh]).sum() + prior * gm) / (w[mh].sum() + prior) if mh.sum() >= 3 else gm
            out[i] = np.clip(b, -100, 100)
    return out


df = rc.frame()
df = df[df.day >= "2027-03-01"].reset_index(drop=True)
t_end = int(rc.core.training_arrays()["t"].max()) + 1
vm = rc.core.fitted(t_end, False, rc.v2.LAM)
full = rc.frame()
rec = rc.v1.recent_spreads(full[["delivery_utc", "spread"]], full.delivery_utc.dt.floor("D"))
df = df.merge(rec, on="delivery_utc", how="left")
s, d = rc.core.predict(vm, df); df["r_v2"] = d + s
df["r_arch"] = rN._pred_ridge(rN._arch_model(), rN._build_arch_features(df))
df["e_v2"], df["e_arch"] = ew_hour_bias(df, "rt", "r_v2"), ew_hour_bias(df, "rt", "r_arch")
df["r_hat_n"] = 0.5 * (df.r_v2 + df.e_v2) + 0.5 * (df.r_arch + df.e_arch)
lf = full.set_index(["day", "hour"]).load_forecaster_2
jl = {}
for dd_ in df.day.unique():
    prev = str((pd.Timestamp(dd_) - pd.Timedelta(days=1)).date())
    a, b = lf.get((dd_, 0)), lf.get((prev, 23))
    jl[dd_] = float(np.clip((a - b) / rN.LOAD_F2_SD, -4, 4)) if a is not None and b is not None and np.isfinite(a) and np.isfinite(b) else 0.0
df["jlz"] = df.day.map(jl)
F = df.set_index("delivery_utc")

_b = pd.read_parquet(TMP / "base.parquet")
Q = pd.DataFrame(dict(day=_b.day.astype(str), h=_b.h.astype(int), s=_b.S.fillna(0.0), sh=_b.sh.fillna(0.0),
                      jz=_b.jz.fillna(0.0), w=_b.jw.fillna(0.0))).drop_duplicates(["day", "h"], keep="last") \
    .set_index(["day", "h"])
DL = pd.read_parquet(TMP / "delta.parquet")
DAYC = [c for c in DL.columns if c.startswith("B")]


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


def qlive(r, h):
    return 40.0 * r.jz if h < 6 else 0.641 * r.s + 2.0 * r.sh + 80.0 * r.jz * r.w


def lad(c):
    return rN.convex_mm_ladder(float(c), CAP, CAP, 10, rc.LO, rc.HI)


def skew(o, db=0.0, ds=0.0):
    return [(sd, lim + (db if sd == "buy" else ds), v) for sd, lim, v in o]


rows = []
for day, f in sorted(cf.items()):
    if day < "2027-04-05" or day > "2027-09-21" or day not in books or day not in DL.index:
        continue
    dl = DL.loc[day]
    for pr in json.loads(Path(f).read_text())["products"]:
        t = pd.Timestamp(pr["delivery_start"]).tz_convert("UTC"); h = t.hour
        if t not in F.index or (day, h) not in Q.index:
            continue
        r = F.loc[t]
        if not (np.isfinite(r.r_hat_n) and np.isfinite(r.rt)):
            continue
        qq = Q.loc[(day, h)]
        q0 = qlive(qq, h); ql = float(np.clip(q0, -CAP, CAP))
        xN = (rN.EXTRA_NIGHT_WIND_EUR * qq.jz if h < 6 else rN.EXTRA_EVE_WIND_EUR * qq.jz if h >= 18 else 0.0) \
            + rN.LOAD_F2_JUMP_EUR * r.jlz * (1.0 if h < 12 else 0.5)
        pp = np.asarray(pr["price_eur_mwh"], float)
        S = np.asarray(pr["cumulative_supply_mw"], float); D = np.asarray(pr["cumulative_demand_mw"], float)
        live = books[day].get(h, [])
        Sb, Db = rc.strip(pp, S, D, live)
        base = lad(r.r_hat_n + 0.60 * ql + xN)
        C = {"OWN": live, "N": base}
        for c in DAYC:
            C[c] = lad(r.r_hat_n + 0.60 * float(np.clip(ql - dl[c], -CAP, CAP)) + xN)
        C["B8 SKB4"] = skew(base, db=-4.0)
        C["B9 SKS4"] = skew(base, ds=+4.0)
        C["B10 SKBL4"] = skew(base, db=-4.0) if dl.qbar > 0 else base
        rec_ = dict(t=t, day=day, h=h, rt=r.rt, da=r.da, q_own=nets[day].get(h, 0.0), ql=ql, qbar=dl.qbar)
        for nm, o in C.items():
            q, cp = rc.reclear(pp, Sb, Db, o)
            rec_[nm + "|q"], rec_[nm + "|cp"] = q, cp
        rows.append(rec_)

R = pd.DataFrame(rows); R.to_parquet(TMP / "rows.parquet")
print(f"rows {len(R)}, days {R.day.nunique()}, {R.day.min()}..{R.day.max()}; full-24h days "
      f"{int((R.groupby('day').size() == 24).sum())}")
print(f"sanity OWN re-clear vs logged fill: corr {np.corrcoef(R['OWN|q'], R.q_own)[0, 1]:.4f}, "
      f"mean|d| {np.abs(R['OWN|q'] - R.q_own).mean():.3f} MW; cp vs DA mean|d| {np.abs(R['OWN|cp'] - R.da).mean():.3f}")
print(f"N: corr(q, q_own) {np.corrcoef(R['N|q'], R.q_own)[0, 1]:.3f}  mean q {R['N|q'].mean():+.1f}  mean|q| {R['N|q'].abs().mean():.1f}")


# ---- scoring: increment vs N, paired per day
kz = pd.read_parquet(TMP / "kz_days.parquet").regime
NAMES = DAYC + ["B8 SKB4", "B9 SKS4", "B10 SKBL4"]


def dpnl(nm, k):
    q, cp = R[nm + "|q"], R[nm + "|cp"]
    return (q * (R.rt - k * (q - R.q_own) - cp)).groupby(R.day).sum()


def st(x):
    x = x.dropna(); n = len(x)
    t = x.mean() / x.std(ddof=1) * np.sqrt(n) if n > 2 and x.std() > 0 else 0.0
    ex5 = x.drop(x.nlargest(5).index).mean() if n > 5 else np.nan
    return x.mean(), t, ex5, n


WIN = [("04-05..09-21", "2027-04-05", "2027-09-22"), ("04-05..06-30", "2027-04-05", "2027-07-01"),
       ("OOS 07-01..09-21", "2027-07-01", "2027-09-22")]
for k in (0.02, 0.0087, 0.028):
    base = dpnl("N", k)
    print(f"\n===== k {k}  base N: " + "  ".join(f"{w} {st(base[(base.index >= a) & (base.index < b)])[0]:+.0f}"
                                               f" (t {st(base[(base.index >= a) & (base.index < b)])[1]:+.2f})"
                                               for w, a, b in WIN)
          + f"   OWN {dpnl('OWN', k).mean():+.0f}")
    for nm in NAMES:
        d = dpnl(nm, k) - base
        out = []
        for w, a, b in WIN:
            m_, t_, e_, n_ = st(d[(d.index >= a) & (d.index < b)])
            out.append(f"{w} {m_:+6.0f} (t {t_:+5.2f}, ex5 {e_:+6.0f})")
        line = f"  {nm:10s} " + " | ".join(out)
        if k == 0.02:
            rg = kz.reindex(d.index)
            mo = d.groupby(pd.to_datetime(d.index).to_period("M")).mean()
            trig = (DL.loc[d.index, nm].abs() > 1e-9).mean() if nm in DL else np.nan
            line += ("\n             sell " + f"{d[rg == 'one_sided_sell'].mean():+.0f}(n{(rg == 'one_sided_sell').sum()})"
                     f" buy {d[rg == 'one_sided_buy'].mean():+.0f}(n{(rg == 'one_sided_buy').sum()})"
                     f" mixed {d[rg == 'mixed'].mean():+.0f}  trig {trig:.2f}  months "
                     + " ".join(f"{p.strftime('%m')}:{v:+.0f}" for p, v in mo.items()))
        print(line)
