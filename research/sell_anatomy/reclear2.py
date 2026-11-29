"""Round 2 (sell_anatomy): same as reclear.py, extended to 2027-09-21 (curves + VM own-book log pnl_vm.jsonl end there),
base S from /tmp/sell_anat2/base.parquet, plus the new leg-specific variant Nt05/Ot05 (positive part of the tilt legs
shape + jump (+ HEAD extra wind/load EUR) halved in the MM centre; S leg untouched). Writes /tmp/sell_anat2/rows.parquet.

Round 1 docstring: Curve re-clear rows for the sell-day anatomy and the asymmetric long-cut fix (research/sell_anatomy).

Two base books, both = v2rs selector q_live (day 0.641*S + 2*shape14 + 80*z*w(h), night 40*z) executed as the R_hat
convex MM ladder centred at R_hat + alpha*q_live (strategy_rhat_mm.decide_unified):
  O  = task-spec master (alpha 0.55, ladder 12..62, 14-day flat hour bias; strategy_rhat_mm @ 2a9c2b4^)
  N  = master HEAD 2a9c2b4 (alpha 0.60, ladder 8..44, EWMA hl 5d/21d bias, +25/+12 EUR/z night/evening wind,
       -6 EUR/z load_f2 midnight jump)
Variants per base (applied per day later via a flag, exact because hours clear independently):
  b05/b0   buy side of the ladder capped at 0.5*180 / 0 MW (sells unchanged)   [BUY_OFF_UTC-style]
  q05/q0   long part of q_live scaled 0.5 / 0 before the alpha shift            [centre-only]
Released curves (data/orders_decode + data/sf_shadow, to 2027-07-30), own logged book (VM pnl.jsonl, from 04-05)
stripped, candidate inserted, all 24 h. pnl_h = q*(rt - k*(q - q_own) - cp). No API calls.
  .venv/bin/python -I research/sell_anatomy/reclear.py
"""
import importlib.util, json, subprocess
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path("/home/dev/projects/personal/second-foundation-quant")
TMP = Path("/tmp/sell_anat2")
TMP.mkdir(exist_ok=True)
spec = importlib.util.spec_from_file_location("rc", ROOT / "research/rhat_mm_verify/reclear.py")
rc = importlib.util.module_from_spec(spec); spec.loader.exec_module(rc)


def load_rmm(rev, name):
    src = subprocess.run(["git", "-C", str(ROOT), "show", f"{rev}:bot/strategy_rhat_mm.py"], capture_output=True,
                         text=True, check=True).stdout
    p = TMP / f"{name}.py"; p.write_text(src)
    sp = importlib.util.spec_from_file_location(name, p); m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m); m.ROOT = ROOT
    return m


rO, rN = load_rmm("2a9c2b4^", "rmm_old"), load_rmm("2a9c2b4", "rmm_new")
assert (rO.M_START, rO.M_END, rN.M_START, rN.M_END) == (12.0, 62.0, 8.0, 44.0)


def ew_hour_bias(df, tgt_col, pred_col, days=21, hl=5.0, prior=2.0):
    """strategy_rhat_mm @ 2a9c2b4 _causal_r_bias: hours with t+1h <= gate (D-1 12:00) in the last 21 d, weight
    0.5**(age_d/5) from the gate, per-hour weighted mean shrunk to the weighted global mean with prior 2."""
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
t_end = int(rc.core.training_arrays()["t"].max()) + 1
vm = rc.core.fitted(t_end, False, rc.v2.LAM)
rec = rc.v1.recent_spreads(df[["delivery_utc", "spread"]], df.delivery_utc.dt.floor("D"))
df = df.merge(rec, on="delivery_utc", how="left")
s, d = rc.core.predict(vm, df); df["r_v2"] = d + s; df["d_v2"], df["s_v2"] = d, s
df["r_arch"] = rO._pred_ridge(rO._arch_model(), rO._build_arch_features(df))
df["b_v2"], df["b_arch"] = rc.causal_hour_bias(df, "rt", "r_v2"), rc.causal_hour_bias(df, "rt", "r_arch")
df["e_v2"], df["e_arch"] = ew_hour_bias(df, "rt", "r_v2"), ew_hour_bias(df, "rt", "r_arch")
df["r_hat"] = 0.5 * (df.r_v2 + df.b_v2) + 0.5 * (df.r_arch + df.b_arch)
df["r_hat_n"] = 0.5 * (df.r_v2 + df.e_v2) + 0.5 * (df.r_arch + df.e_arch)
# load_f2 midnight jump z (gate-legal: D's 00 forecast in D's brief, D-1's 23 from D-1's brief)
lf = df.set_index(["day", "hour"]).load_forecaster_2
jl = {}
for dd in df.day.unique():
    prev = str((pd.Timestamp(dd) - pd.Timedelta(days=1)).date())
    a, b = lf.get((dd, 0)), lf.get((prev, 23))
    jl[dd] = float(np.clip((a - b) / rN.LOAD_F2_SD, -4, 4)) if a is not None and b is not None and np.isfinite(a) and np.isfinite(b) else 0.0
df["jlz"] = df.day.map(jl)
F = df.set_index("delivery_utc")

_b = pd.read_parquet(TMP / "base.parquet")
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


def parts(r, h):
    if h < 6:
        return 0.0, 0.0, 40.0 * r.jz
    return 0.641 * r.s, 2.0 * r.sh, 80.0 * r.jz * r.w


rows = []
for day, f in sorted(cf.items()):
    if day < "2027-04-05" or day not in books:
        continue
    for pr in json.loads(Path(f).read_text())["products"]:
        t = pd.Timestamp(pr["delivery_start"]).tz_convert("UTC"); h = t.hour
        if t not in F.index or (day, h) not in Q.index:
            continue
        r = F.loc[t]
        if not (np.isfinite(r.r_hat) and np.isfinite(r.rt) and np.isfinite(r.r_hat_n)):
            continue
        qq = Q.loc[(day, h)]
        pS, pSh, pJ = parts(qq, h)
        ql = float(np.clip(pS + pSh + pJ, -CAP, CAP))
        xN = (rN.EXTRA_NIGHT_WIND_EUR * qq.jz if h < 6 else rN.EXTRA_EVE_WIND_EUR * qq.jz if h >= 18 else 0.0) \
            + rN.LOAD_F2_JUMP_EUR * r.jlz * (1.0 if h < 12 else 0.5)
        pp = np.asarray(pr["price_eur_mwh"], float)
        S = np.asarray(pr["cumulative_supply_mw"], float); D = np.asarray(pr["cumulative_demand_mw"], float)
        live = books[day].get(h, [])
        Sb, Db = rc.strip(pp, S, D, live)
        cO, cN = r.r_hat + 0.55 * ql, r.r_hat_n + 0.60 * ql + xN
        C = {"OWN": live}
        for nm, mod, c, al, rh in (("O", rO, cO, 0.55, r.r_hat), ("N", rN, cN, 0.60, r.r_hat_n + xN)):
            lad = lambda cc, cb: mod.convex_mm_ladder(float(cc), cb, CAP, 10, rc.LO, rc.HI)
            C[nm] = lad(c, CAP)
            C[nm + "b05"], C[nm + "b0"] = lad(c, 0.5 * CAP), lad(c, 0.0)
            C[nm + "q05"] = lad(rh + al * (0.5 * ql if ql > 0 else ql), CAP)
            C[nm + "q0"] = lad(rh + al * min(ql, 0.0), CAP)
            tE = al * (pSh + pJ) + (xN if nm == "N" else 0.0)      # tilt legs in EUR of centre shift
            C[nm + "t05"] = lad(rh - (xN if nm == "N" else 0.0) + al * pS + (0.5 * tE if tE > 0 else tE), CAP)
            C[nm + "t0"] = lad(rh - (xN if nm == "N" else 0.0) + al * pS + min(tE, 0.0), CAP)   # dose control
        rec_ = dict(t=t, day=day, h=h, rt=r.rt, da=r.da, q_own=nets[day].get(h, 0.0), jz=qq.jz, jlz=r.jlz,
                    r_hat=r.r_hat, r_hat_n=r.r_hat_n, r_v2=r.r_v2, d_v2=r.d_v2, s_v2=r.s_v2, r_arch=r.r_arch,
                    b_v2=r.b_v2, b_arch=r.b_arch, e_v2=r.e_v2, e_arch=r.e_arch, pS=pS, pSh=pSh, pJ=pJ, ql=ql, xN=xN)
        for nm, o in C.items():
            q, cp = rc.reclear(pp, Sb, Db, o)
            rec_[nm + "|q"], rec_[nm + "|cp"] = q, cp
        rows.append(rec_)

R = pd.DataFrame(rows); R.to_parquet(TMP / "rows.parquet")
print(f"rows {len(R)}, days {R.day.nunique()}, {R.day.min()}..{R.day.max()}; full-24h days "
      f"{int((R.groupby('day').size() == 24).sum())}")
print(f"sanity OWN re-clear vs logged fill: corr {np.corrcoef(R['OWN|q'], R.q_own)[0, 1]:.4f}, "
      f"mean|d| {np.abs(R['OWN|q'] - R.q_own).mean():.3f} MW; cp vs DA mean|d| {np.abs(R['OWN|cp'] - R.da).mean():.3f}")
for nm in ("O", "N"):
    print(f"{nm}: corr(q, q_own) {np.corrcoef(R[nm + '|q'], R.q_own)[0, 1]:.3f}  mean q {R[nm + '|q'].mean():+.1f}  "
          f"mean|q| {R[nm + '|q'].abs().mean():.1f}")
